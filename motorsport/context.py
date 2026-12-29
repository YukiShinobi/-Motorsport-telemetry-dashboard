"""Local lap diagnostics. Raw inputs never leave the conversion process."""
from bisect import bisect_right
from collections import defaultdict
from decimal import Decimal
from statistics import median

from .telemetry import coverage


def stint_index(rows):
    spans = []
    seen = set()
    for row in rows:
        number, first, last, age = (row.get(k) for k in
                                    ("stint_number", "lap_start", "lap_end", "tyre_age_at_start"))
        compound = row.get("compound")
        if (any(type(n) is not int or not 1 <= n <= 1_000_000 for n in (number, first, last))
                or number in seen or first > last
                or (age is not None and (type(age) is not int or not 0 <= age <= 1_000_000))
                or (compound is not None and (not isinstance(compound, str) or not compound.strip()))):
            raise ValueError("invalid stint, lap range, compound or tyre age")
        seen.add(number)
        spans.append((first, last, number, compound, age))
    spans.sort()
    for left, right in zip(spans, spans[1:]):
        if left[1] >= right[0] or left[2] >= right[2]:
            raise ValueError("overlapping or out-of-order stints")
    starts = [span[0] for span in spans]

    def lookup(lap):
        i = bisect_right(starts, lap) - 1
        if i < 0 or lap > spans[i][1]:
            return None
        first, _, number, compound, age = spans[i]
        return dict(stint=number, compound=compound.strip().upper() if compound else None,
                    estimated_age_laps=None if age is None else age + lap - first)
    return lookup


def weather_index(rows, session, timestamp):
    observations = {}
    for row in rows:
        if (not isinstance(row, dict) or type(row.get("session_key")) is not int
                or row["session_key"] != session):
            raise ValueError("weather must match the requested session")
        when = timestamp(row.get("date"))
        rain, temp = row.get("rainfall"), row.get("track_temperature")
        if (when in observations
                or (rain is not None and (type(rain) is not int or rain not in (0, 1)))
                or (temp is not None and (type(temp) not in (int, float) or not -80 <= temp <= 100))):
            raise ValueError("check unique weather times, rainfall (0/1) and track temperature (°C)")
        observations[when] = dict(rainfall=rain, track_c=temp, observed_utc=when.isoformat())
    if not observations:
        raise ValueError("empty weather export")
    dates = sorted(observations)

    def lookup(start):
        if start is None:
            return None
        i = bisect_right(dates, start) - 1
        if i < 0 or (age := (start - dates[i]).total_seconds()) > 120:
            return None
        return dict(observations[dates[i]], age_s=age)
    return lookup


def sectors(row):
    parts = [row.get(f"duration_sector_{n}") for n in range(1, 4)]
    if any(v is not None and (type(v) not in (int, float) or not 0 < v <= 86400) for v in parts):
        raise ValueError("sector durations must be positive seconds or null")
    if None in parts or row.get("lap_duration") is None:
        return dict(status="incomplete", residual_ms=None)
    diff = (sum(Decimal(str(v)) for v in parts) - Decimal(str(row["lap_duration"]))) * 1000
    return dict(status="match" if abs(diff) <= 2 else "mismatch", residual_ms=float(diff))


def trace_report(samples, start_s, duration):
    if not samples:
        return dict(samples=0, covered_s=0, leading_s=None, trailing_s=None, internal_gaps_s=None)
    span = samples[-1]["elapsed_s"] - samples[0]["elapsed_s"]
    covered = coverage(samples)["covered_s"]
    return dict(samples=len(samples), covered_s=covered,
                leading_s=max(0, samples[0]["elapsed_s"] - start_s),
                trailing_s=max(0, start_s + duration - samples[-1]["elapsed_s"]),
                internal_gaps_s=max(0, span - covered))


def review(rows, times, boundaries, tyres, weather, samples):
    starts = {lap: dt for dt, lap, _ in boundaries}
    timings = {t["lapNumber"]: t["lapTimeMs"] for t in times}
    traces = defaultdict(list)
    for sample in samples or ():
        traces[sample["lap"]].append(sample)
    laps, groups = [], defaultdict(list)
    for row in sorted(rows, key=lambda r: r["lap_number"]):
        lap = row["lap_number"]
        start = starts.get(lap)
        pit = row.get("is_pit_out_lap")
        if pit is not None and type(pit) is not bool:
            raise ValueError("is_pit_out_lap must be boolean or null")
        tyre = tyres(lap) if tyres else None
        observation = weather(start) if weather else None
        check = sectors(row)
        item = dict(lap=lap, time_ms=timings.get(lap), pit_out=pit, sectors=check,
                    tyre=tyre, weather=observation)
        if samples is not None:
            offset = (start - boundaries[0][0]).total_seconds() if start else None
            item["trace"] = trace_report(traces[lap], offset, row.get("lap_duration"))
        if tyres and weather:
            compound = tyre and tyre["compound"]
            rain = observation and observation["rainfall"]
            reasons = [label for label, exclude in (
                ("untimed", lap not in timings), ("pit_out", pit is True),
                ("unknown_pit_status", pit is None), ("sectors", check["status"] != "match"),
                ("unknown_compound", compound in (None, "UNKNOWN")),
                ("unknown_rainfall", rain is None)) if exclude]
            item["pace_exclusions"] = reasons
            if not reasons:
                groups[compound, rain].append((lap, timings[lap]))
        laps.append(item)
    pace = [dict(compound=c, rainfall=r, laps=[n for n, _ in group],
                 median_ms=median(t for _, t in group)) for (c, r), group in sorted(groups.items())]
    return dict(laps=laps, pace=pace)
