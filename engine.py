"""Local CLIP inference, elapsed-time event alignment and segment retrieval."""

import csv
import hashlib
import io
import math
import os
import re
import urllib.request
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

MODELS = Path(os.getenv("REPLAY_MODELS", ".cache/models"))
HASHES = {
    "tokenizer.json": "f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd",
    "onnx/text_model_quantized.onnx": "73baab855d406190da9faa498cfedf65f15cf309f4cc7385b7b032e6d08e5c3a",
    "onnx/vision_model_quantized.onnx": "583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299",
}


def setup():
    MODELS.mkdir(parents=True, exist_ok=True)
    for key, digest in HASHES.items():
        dest = MODELS / Path(key).name
        file = dest if dest.exists() else dest.with_suffix(".part")
        if file != dest:
            print("Downloading", key, flush=True)
            urllib.request.urlretrieve(
                "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main/"
                + key,
                file,
            )
        if hashlib.sha256(file.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Check model hash before using {file}")
        file.replace(dest)


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-8)


@lru_cache
def model(kind):
    import onnxruntime as ort

    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 3
    return ort.InferenceSession(
        str(MODELS / f"{kind}_model_quantized.onnx"),
        opt,
        providers=["CPUExecutionProvider"],
    )


def encode(images):
    batch = (
        np.stack(
            [
                np.asarray(ImageOps.fit(im, (224, 224), Image.Resampling.BICUBIC))
                for im in images
            ]
        ).astype("float32")
        / 255
    )
    batch -= [0.48145466, 0.4578275, 0.40821073]
    batch /= [0.26862954, 0.26130258, 0.27577711]
    return unit(
        model("vision").run(None, {"pixel_values": batch.transpose(0, 3, 1, 2)})[0]
    )


@lru_cache(maxsize=128)
def query_vector(query):
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(MODELS / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=77)
    ids = tokenizer.encode("a basketball game, " + query).ids
    return unit(
        model("text").run(None, {"input_ids": np.array([ids], dtype=np.int64)})[0]
    )[0]


def events(raw, duration):
    if not raw.strip():
        return []
    rows = []
    for row in csv.DictReader(io.StringIO(raw.lstrip("\ufeff"))):
        t = float(row["seconds"])
        if not 0 <= t < duration or not row["description"].strip():
            raise ValueError("Check event times and descriptions")
        rows.append((t, row.get("period", "").strip(), row["description"].strip()))
    if not rows:
        raise ValueError("Expected seconds,period,description in CSV")
    return sorted(rows)


def tokens(s):
    s = re.sub(
        r"\b(?:three[ -]pointer|3pt|three[ -]point|3[ -]point)\b", "three", s.lower()
    )
    return [
        w
        for w in re.findall(r"[a-z0-9]+", s)
        if w
        not in {
            "find",
            "show",
            "me",
            "a",
            "all",
            "the",
            "of",
            "in",
            "and",
            "with",
            "from",
            "plays",
            "where",
        }
    ]


def bm25(query, docs):
    bags = [Counter(tokens(d)) for d in docs]
    avg = sum(b.total() for b in bags) / max(1, len(bags)) or 1
    scores = np.zeros(len(bags))
    for w in set(tokens(query)):
        df = sum(w in b for b in bags)
        weight = math.log((len(bags) + 1) / (df + 0.5))
        for i, b in enumerate(bags):
            scores[i] += (
                weight * 2.2 * b[w] / (b[w] + 1.2 * (0.25 + 0.75 * b.total() / avg))
            )
    return scores


def rank(times, vectors, rows, query, mode, period, duration, k=8):
    # Associate each event to exactly one sampled frame, including stoppages.
    labels = [[] for _ in times]
    for sec, p, desc in rows:
        if not period or period == p:
            labels[int(np.argmin(abs(times - sec)))].append((p, desc))
    ids = [i for i, l in enumerate(labels) if l or not period]
    if not ids:
        return []
    docs = [" ".join(d for _, d in labels[i]) for i in ids]
    scores = np.zeros(len(ids))
    evidence = [[] for _ in ids]
    if query and mode != "events":
        similarity = vectors[ids] @ query_vector(query)
        for pos, j in enumerate(np.argsort(-similarity, kind="stable")):
            scores[j] += 1 / (20 + pos)
            evidence[j].append(f"CLIP {similarity[j]:.3f}")
    if query and mode != "visual":
        lexical = bm25(query, docs)
        for pos, j in enumerate(np.argsort(-lexical, kind="stable")):
            if lexical[j] <= 0:
                break
            scores[j] += 1.4 / (20 + pos)
            evidence[j].append(f"BM25 {lexical[j]:.2f}")
    result = []
    for j in np.argsort(-scores, kind="stable"):
        i = ids[j]
        t = float(times[i])
        if query and not evidence[j]:
            continue
        if any(abs(r["at"] - t) < 5 for r in result):
            continue
        result.append(
            {
                "at": t,
                "start": max(0, t - 4),
                "end": min(duration, t + 4),
                "frame": int(i),
                "title": docs[j] or "Visual match",
                "evidence": evidence[j],
                "period": ", ".join(sorted({p for p, _ in labels[i] if p})),
            }
        )
        if len(result) >= k:
            break
    return result


if __name__ == "__main__":
    setup()
