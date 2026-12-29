"""Strict single-car telemetry import; explicit SI-derived units."""
import csv
import json
import math
import sys
from collections import defaultdict

FIELDS = ["lap", "elapsed_s", "speed_kph", "throttle_pct", "brake_pct", "gear"]

def read_samples(path):
    samples = []
    previous_time = -1.0
    previous_lap = 0
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, strict=True)
        if reader.fieldnames != FIELDS:
            raise ValueError("CSV header must be: " + ",".join(FIELDS))
        for line, row in enumerate(reader, 2):
            try:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("wrong column count")
                sample = {key: float(row[key]) for key in FIELDS}
                if not all(math.isfinite(value) for value in sample.values()):
                    raise ValueError("values must be finite")
                for key in ("lap", "gear"):
                    if not sample[key].is_integer():
                        raise ValueError(key + " must be an integer")
                    sample[key] = int(sample[key])
                if sample["lap"] > 1_000_000 or sample["elapsed_s"] > 1e9 or sample["speed_kph"] > 2000:
                    raise ValueError("sample exceeds supported ranges")
                if sample["lap"] < 1 or sample["lap"] < previous_lap:
                    raise ValueError("laps must be positive and non-decreasing")
                if sample["elapsed_s"] < 0 or sample["elapsed_s"] <= previous_time:
                    raise ValueError("session time must strictly increase")
                if sample["speed_kph"] < 0 or not 0 <= sample["gear"] <= 8:
                    raise ValueError("invalid speed or gear")
                if any(not 0 <= sample[key] <= 100 for key in ("throttle_pct", "brake_pct")):
                    raise ValueError("pedal percentages must be between 0 and 100")
            except (ValueError, TypeError) as error:
                raise ValueError(f"Line {line}: {error}") from error
            previous_time, previous_lap = sample["elapsed_s"], sample["lap"]
            samples.append(sample)
    if not samples:
        raise ValueError("CSV contains no samples")
    return samples

def coverage(rows):
    covered = distance = 0.0
    excluded = 0
    for left, right in zip(rows, rows[1:]):
        dt = right["elapsed_s"] - left["elapsed_s"]
        if dt > 1:
            excluded += 1
            continue
        covered += dt
        distance += (left["speed_kph"] + right["speed_kph"]) * 0.5 * dt / 3.6
    return dict(covered_s=covered, estimated_distance_m=distance, excluded_gaps=excluded,
                time_mean_speed_kph=distance * 3.6 / covered if covered else None)

def gap_report(rows, threshold_s=1.0):
    """Return exact recording gaps without hiding their lap boundaries."""
    if not rows or isinstance(threshold_s, bool) or not isinstance(threshold_s, (int, float)):
        raise ValueError("rows and a numeric threshold are required")
    if not math.isfinite(threshold_s) or threshold_s <= 0:
        raise ValueError("threshold_s must be finite and positive")
    gaps = []
    for left, right in zip(rows, rows[1:]):
        delta = right["elapsed_s"] - left["elapsed_s"]
        if delta > threshold_s:
            gaps.append({"from_lap": left["lap"], "to_lap": right["lap"],
                         "from_s": left["elapsed_s"], "to_s": right["elapsed_s"],
                         "duration_s": delta})
    return {"threshold_s": threshold_s, "count": len(gaps),
            "total_missing_s": sum(g["duration_s"] for g in gaps), "gaps": gaps}


def summarize(samples):
    groups = defaultdict(list)
    for sample in samples:
        groups[sample["lap"]].append(sample)
    return [{"lap": lap, "samples": len(rows), **coverage(rows),
             "sample_span_s": rows[-1]["elapsed_s"] - rows[0]["elapsed_s"],
             "min_speed_kph": min(row["speed_kph"] for row in rows),
             "max_speed_kph": max(row["speed_kph"] for row in rows),
             "sample_mean_speed_kph": sum(row["speed_kph"] for row in rows) / len(rows)}
            for lap, rows in sorted(groups.items())]

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m motorsport.telemetry FILE.csv")
    try:
        print(json.dumps(summarize(read_samples(sys.argv[1])), indent=2))
    except (ValueError, OSError, csv.Error) as error:
        raise SystemExit(str(error))
