"""Explainable quality checks for already validated telemetry samples.

The audit is deliberately conservative: it reports suspicious observations but
never changes the source rows. Thresholds are modelling assumptions and are
returned with the report so a downstream UI can explain them.
"""
from __future__ import annotations

from collections import Counter
from math import isfinite


def audit(samples, *, max_gap_s=1.0, max_speed_step_kph=80.0,
          control_overlap_pct=10.0):
    """Return a deterministic quality report for dashboard-shaped rows.

    Findings are grouped by kind and include zero-based row indexes. The five
    checks cover missing coverage, abrupt speed changes, simultaneous control
    inputs, lap-number skips, and lap-boundary timing anomalies.
    """
    if not isinstance(samples, list) or not samples:
        raise ValueError("samples must be a non-empty list")
    for name, value in (("max_gap_s", max_gap_s),
                        ("max_speed_step_kph", max_speed_step_kph),
                        ("control_overlap_pct", control_overlap_pct)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and positive")

    findings = []
    for index, row in enumerate(samples):
        if not isinstance(row, dict):
            raise ValueError("each sample must be an object")
        required = {"lap", "elapsed_s", "speed_kph", "throttle_pct", "brake_pct"}
        if not required <= row.keys():
            raise ValueError("sample is missing required telemetry fields")
        if index:
            previous = samples[index - 1]
            dt = row["elapsed_s"] - previous["elapsed_s"]
            if dt > max_gap_s:
                findings.append({"kind": "missing_coverage", "row": index,
                                 "gap_s": round(dt, 6)})
            if abs(row["speed_kph"] - previous["speed_kph"]) > max_speed_step_kph:
                findings.append({"kind": "speed_step", "row": index,
                                 "delta_kph": round(row["speed_kph"] - previous["speed_kph"], 6)})
            if row["lap"] > previous["lap"] + 1:
                findings.append({"kind": "lap_skip", "row": index,
                                 "from_lap": previous["lap"], "to_lap": row["lap"]})
            if row["lap"] != previous["lap"] and dt > max_gap_s:
                findings.append({"kind": "boundary_gap", "row": index,
                                 "lap": row["lap"], "gap_s": round(dt, 6)})
        if row["throttle_pct"] >= control_overlap_pct and row["brake_pct"] >= control_overlap_pct:
            findings.append({"kind": "control_overlap", "row": index,
                             "throttle_pct": row["throttle_pct"],
                             "brake_pct": row["brake_pct"]})

    counts = Counter(item["kind"] for item in findings)
    return {
        "sample_count": len(samples),
        "lap_count": len({row["lap"] for row in samples}),
        "findings": findings,
        "counts": dict(sorted(counts.items())),
        "assumptions": {"max_gap_s": max_gap_s,
                        "max_speed_step_kph": max_speed_step_kph,
                        "control_overlap_pct": control_overlap_pct},
        "status": "review" if findings else "clean",
    }
