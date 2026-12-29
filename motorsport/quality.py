"""Quality audit for an already validated telemetry recording."""
from collections import Counter


def audit(samples, max_gap_s=1.0):
    """Return actionable coverage and channel-quality metrics.

    ``read_samples`` performs hard validation. This report deliberately keeps
    soft quality findings (long gaps and sparse laps) so a review can decide
    whether a trace is suitable for comparison.
    """
    if max_gap_s <= 0:
        raise ValueError("max_gap_s must be positive")
    if not samples:
        raise ValueError("samples must not be empty")
    laps = Counter(row["lap"] for row in samples)
    gaps = []
    for left, right in zip(samples, samples[1:]):
        if left["lap"] == right["lap"]:
            dt = right["elapsed_s"] - left["elapsed_s"]
            if dt > max_gap_s:
                gaps.append({"lap": left["lap"], "start_s": left["elapsed_s"],
                             "end_s": right["elapsed_s"], "duration_s": dt})
    return {"samples": len(samples), "laps": len(laps),
            "lap_sample_counts": dict(sorted(laps.items())),
            "long_gaps": gaps, "long_gap_count": len(gaps),
            "first_s": samples[0]["elapsed_s"],
            "last_s": samples[-1]["elapsed_s"],
            "usable": not gaps}
