"""Compare retrieval modes on single-target elapsed-time judgments."""

import argparse
import csv
from statistics import mean

from app import library, search


def metrics(ranks):
    return [mean(float(0 < r <= k) for r in ranks) for k in (1, 3)] + [
        mean(1 / r if r else 0 for r in ranks)
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("film", nargs="?")
    parser.add_argument("queries", nargs="?", default="questions.csv")
    args = parser.parse_args()
    key = args.film or next(
        (f["id"] for f in library() if f["name"] == "Half-court drill.mp4"), None
    )
    if not key:
        parser.error("Index the sample first or specify a film ID and query CSV.")
    with open(args.queries) as src:
        cases = list(csv.DictReader(src))
    print("mode    Hit@1 Hit@3 MRR@8  ranks (0 = miss)")
    for mode in ["visual", "events", "hybrid"]:
        ranks = []
        for case in cases:
            hits = search(key, case["query"], mode, case.get("period", ""))
            ranks.append(
                next(
                    (
                        i
                        for i, h in enumerate(hits, 1)
                        if abs(h["at"] - float(case["target"])) <= 2
                    ),
                    0,
                )
            )
        print(f"{mode:7}", *(f"{v:.3f}" for v in metrics(ranks)), ranks)
