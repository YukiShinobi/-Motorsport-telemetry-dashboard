"""Estimate elapsed time to common distance marks from each lap's first observation."""
import argparse
import csv
import json
from math import sqrt
from pathlib import Path

from .telemetry import read_samples


def crossings(rows, step):
    if not rows:
        raise ValueError("unknown lap")
    origin = rows[0]["elapsed_s"]
    distance, target = 0.0, step
    for left, right in zip(rows, rows[1:]):
        dt = right["elapsed_s"] - left["elapsed_s"]
        if dt > 1:
            break  # After a gap we no longer know the distance from the start.
        u, v = left["speed_kph"] / 3.6, right["speed_kph"] / 3.6
        end = distance + (u + v) * dt / 2
        while target <= end:
            # Invert linear-speed integration using the mean of entry and crossing speeds.
            offset = target - distance
            speed = sqrt(max(0, u*u + 2*(v-u)*offset/dt))
            elapsed = left["elapsed_s"] - origin + min(dt, 2*offset/(u+speed))
            yield target, elapsed
            target += step
        distance = end


def compare(samples, baseline, candidate, step=100):
    if type(step) is not int or not 10 <= step <= 10000:
        raise ValueError("step must be 10–10000 metres")
    traces = [[row for row in samples if row["lap"] == lap] for lap in (baseline, candidate)]
    if not all(traces) or baseline == candidate:
        raise ValueError("choose two distinct recorded laps")
    limits = {}
    for lap, trace in zip((baseline, candidate), traces):
        gap = next((i for i in range(1, len(trace))
                    if trace[i]["elapsed_s"] - trace[i-1]["elapsed_s"] > 1), None)
        limits[lap] = dict(end="gap" if gap else "last_sample",
                           elapsed_s=trace[(gap or len(trace))-1]["elapsed_s"])
    marks = []
    for (metres, a), (_, b) in zip(*(crossings(trace, step) for trace in traces)):
        if len(marks) >= 10000:
            raise ValueError("too many distance marks, use a larger step")
        marks.append(dict(distance_m=metres, baseline_s=a, candidate_s=b, delta_s=b-a))
    return dict(baseline=baseline, candidate=candidate, step_m=step, limits=limits, marks=marks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("baseline", type=int)
    parser.add_argument("candidate", type=int)
    parser.add_argument("--step", type=int, default=100)
    args = parser.parse_args()
    try:
        result = compare(read_samples(args.file), args.baseline, args.candidate, args.step)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
