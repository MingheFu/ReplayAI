"""Map countdown clock entries to elapsed video time using manual anchors."""

import csv
import itertools
import math
import sys
from collections import defaultdict


def clock(value):
    minutes, seconds = value.split(":")
    if not minutes.isdigit() or not 0 <= float(seconds) < 60:
        raise ValueError("Expected M:SS or M:SS.s")
    return 60 * int(minutes) + float(seconds)


def timeline(rows):
    periods = defaultdict(list)
    for row in rows:
        p = row["period"]
        periods[p].append((float(row["seconds"]), clock(row["clock"])))
    for points in periods.values():
        points.sort()
        for i, (time, remaining) in enumerate(points):
            if (
                not math.isfinite(time)
                or time < 0
                or (i and (points[i - 1][0] >= time or points[i - 1][1] < remaining))
            ):
                raise ValueError(
                    "Check elapsed times and countdown order within each period"
                )
    return periods


def locate(points, target):
    # During a stoppage pick the first observation of the frozen clock.
    for t, c in points:
        if c == target:
            return t
    for (a, x), (b, y) in itertools.pairwise(points):
        if x > target > y and b - a <= 90:
            return a + (b - a) * (x - target) / (x - y)
    return None


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("python align.py anchors.csv plays.csv > events.csv")
    with open(sys.argv[1]) as f:
        periods = timeline(csv.DictReader(f))
    out = csv.writer(sys.stdout)
    out.writerow(["seconds", "period", "description"])
    with open(sys.argv[2]) as f:
        for row in csv.DictReader(f):
            p = row["period"]
            t = locate(periods[p], clock(row["clock"]))
            if t is None:
                print("Skipped", p, row["clock"], file=sys.stderr)
            else:
                out.writerow([round(t, 3), p, row["description"]])
