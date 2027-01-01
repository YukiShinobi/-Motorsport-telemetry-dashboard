"""Deterministic, provenance-aware session report for telemetry review."""
import argparse
import hashlib
import json
from pathlib import Path

from .telemetry import read_samples, summarize


def report(samples, source="unknown", input_sha256=None):
    """Build a compact session-level report without changing lap payloads."""
    laps = summarize(samples)
    numbers = [row["lap"] for row in laps]
    expected = list(range(numbers[0], numbers[-1] + 1))
    missing = [lap for lap in expected if lap not in numbers]
    samples_count = len(samples)
    covered = sum(row["covered_s"] for row in laps)
    distance = sum(row["estimated_distance_m"] for row in laps)
    gaps = sum(row["excluded_gaps"] for row in laps)
    observed_span = samples[-1]["elapsed_s"] - samples[0]["elapsed_s"]
    coverage = covered / observed_span if observed_span else 1.0
    quality = "good" if not missing and gaps == 0 and coverage >= .98 else (
        "review" if coverage >= .8 else "poor")
    result = {
        "schema": "telemetry-session-report.v1",
        "source": source,
        "input_sha256": input_sha256,
        "lap_start": numbers[0], "lap_end": numbers[-1], "lap_count": len(laps),
        "missing_laps": missing, "sample_count": samples_count,
        "observed_span_s": observed_span, "covered_s": covered,
        "coverage_ratio": coverage, "estimated_distance_m": distance,
        "excluded_gaps": gaps, "quality": quality, "laps": laps,
    }
    return result


def from_file(path, source="local CSV"):
    path = Path(path)
    raw = path.read_bytes()
    return report(read_samples(path), source, hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(from_file(args.csv), indent=2))
    except (OSError, ValueError) as error:
        parser.error(str(error))
