"""One local library. Serialize indexing to keep memory use predictable."""

import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from starlette.middleware.trustedhost import TrustedHostMiddleware

from engine import encode, events, rank

app = FastAPI()
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
app.mount("/ui", StaticFiles(directory="web"), name="ui")
root = Path(".cache/library")
root.mkdir(parents=True, exist_ok=True)
pool = ThreadPoolExecutor(max_workers=1)
jobs = {}


@app.get("/")
def home():
    return FileResponse("web/index.html")


def directory(key):
    path = root / key
    if len(key) != 32 or not key.isalnum() or not path.is_dir():
        raise HTTPException(404)
    return path


def index(path, meta):
    status = jobs[path.name]
    try:
        step = meta["step"]
        count = max(1, round(meta["duration"] / step))
        command = [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-protocol_whitelist",
            "file",
            "-f",
            "mov",
            "-i",
            str(path / "film.mp4"),
            "-an",
            "-vf",
            f"fps=1/{step}:round=up,scale=448:252:force_original_aspect_ratio=decrease,pad=448:252:(ow-iw)/2:(oh-ih)/2",
            "-frames:v",
            str(count + 1),
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "pipe:1",
        ]
        vectors, batch = [], []
        size = 448 * 252 * 3
        with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
            try:
                while data := process.stdout.read(size):
                    image = Image.frombytes("RGB", (448, 252), data)
                    image.save(path / f"{len(vectors) + len(batch)}.jpg", quality=80)
                    batch.append(image)
                    if len(batch) == 4:
                        vectors.extend(encode(batch))
                        batch.clear()
                        status["progress"] = min(99, round(100 * len(vectors) / count))
                if batch:
                    vectors.extend(encode(batch))
                if process.wait() or not vectors:
                    raise ValueError("No readable frames")
            finally:
                if process.poll() is None:
                    process.kill()
        np.savez(
            path / "index.npz",
            times=np.arange(len(vectors)) * step,
            vectors=np.stack(vectors),
        )
        meta["frames"] = len(vectors)
        (path / "meta.tmp").write_text(json.dumps(meta))
        (path / "meta.tmp").rename(path / "meta.json")
        status.update(state="ready", progress=100)
    except Exception as exc:  # noqa: BLE001 - report worker failure or clean up partial upload
        status.update(state="error", error=str(exc))
        shutil.rmtree(path, ignore_errors=True)


@app.post("/films")
def upload(
    video: Annotated[UploadFile, File()],
    csv_text: str = Form(""),
    step: int = Form(2, ge=1, le=10),
):
    path = root / uuid4().hex
    path.mkdir()
    try:
        with (path / "film.mp4").open("wb") as dest:
            shutil.copyfileobj(video.file, dest)
        duration = float(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-protocol_whitelist",
                    "file",
                    "-f",
                    "mov",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "csv=p=0",
                    str(path / "film.mp4"),
                ],
                timeout=20,
            )
        )
        if not 0 < duration <= 14400:
            raise ValueError("Choose a video under four hours")
        rows = events(csv_text, duration)
    except Exception as exc:  # noqa: BLE001 - report worker failure or clean up partial upload
        shutil.rmtree(path)
        raise HTTPException(422, "Check MP4 and CSV input: " + str(exc))
    meta = {
        "id": path.name,
        "name": video.filename,
        "duration": duration,
        "rows": rows,
        "step": step,
        "hasEvents": bool(rows),
        "periods": sorted({p for _, p, _ in rows if p}),
    }
    jobs[path.name] = {"state": "indexing", "progress": 0}
    pool.submit(index, path, meta)
    return {"id": path.name}


@app.get("/jobs/{key}")
def progress(key: str):
    return jobs.get(
        key, {"state": "error", "error": "Job expired. Reload the library."}
    )


@app.get("/films")
def library():
    return [
        {k: v for k, v in json.loads(f.read_text()).items() if k != "rows"}
        for f in sorted(
            root.glob("*/meta.json"), key=lambda f: f.stat().st_mtime, reverse=True
        )
    ]


@app.get("/films/{key}/search")
def search(
    key: str,
    q: str = "",
    mode: Literal["visual", "events", "hybrid"] = "hybrid",
    period: str = "",
):
    d = directory(key)
    meta = json.loads((d / "meta.json").read_text())
    with np.load(d / "index.npz") as data:
        return rank(
            data["times"],
            data["vectors"],
            meta["rows"],
            q.strip(),
            mode,
            period,
            meta["duration"],
        )


@app.get("/films/{key}/frame/{number}")
def frame(key: str, number: int):
    return FileResponse(directory(key) / f"{number}.jpg")


@app.get("/films/{key}/video")
def film(key: str):
    return FileResponse(directory(key) / "film.mp4", media_type="video/mp4")


@app.post("/sample")
def sample():
    import sys
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        subprocess.run(
            [sys.executable, str(Path("demo.py").resolve())],
            cwd=tmp,
            check=True,
            timeout=90,
        )
        with open(Path(tmp) / "drill.mp4", "rb") as src:
            return upload(
                UploadFile(src, filename="Half-court drill.mp4"),
                (Path(tmp) / "drill.csv").read_text(),
                2,
            )
