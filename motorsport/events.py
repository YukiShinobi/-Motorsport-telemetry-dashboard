"""Small, deterministic driving-event extraction helpers."""


def braking_zones(samples, threshold=20.0):
    """Find contiguous intervals where brake percentage reaches ``threshold``."""
    if threshold < 0 or threshold > 100:
        raise ValueError("threshold must be between 0 and 100")
    zones, start, peak = [], None, 0.0
    for row in samples:
        active = row["brake_pct"] >= threshold
        if active and start is None:
            start, peak = row["elapsed_s"], row["brake_pct"]
        elif active:
            peak = max(peak, row["brake_pct"])
        elif start is not None:
            zones.append({"start_s": start, "end_s": previous["elapsed_s"],
                          "peak_brake_pct": peak})
            start = None
        previous = row
    if start is not None:
        zones.append({"start_s": start, "end_s": previous["elapsed_s"],
                      "peak_brake_pct": peak})
    return zones


def gear_shifts(samples):
    """Return each gear transition with its signed direction."""
    if not samples:
        return []
    result = []
    for left, right in zip(samples, samples[1:]):
        if left["gear"] != right["gear"]:
            result.append({"at_s": right["elapsed_s"], "from": left["gear"],
                           "to": right["gear"], "direction": "up" if right["gear"] > left["gear"] else "down"})
    return result
