"""Offline educational conversion of one car's historical OpenF1 JSON exports."""
import argparse
from bisect import bisect_right
import csv
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .context import pit_index, review, stint_index, weather_index
from .telemetry import FIELDS, read_samples


def timestamp(text):
    if not isinstance(text, str):
        raise ValueError("expected ISO date with timezone")
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timestamp needs a UTC offset")
    return dt.astimezone(timezone.utc)


def positive_id(value):
    if type(value) is not int or not 1 <= value <= 1_000_000:
        raise ValueError("invalid lap, session or driver identifier")
    return value


def records(raw, session, driver, *, allow_empty=False):
    rows = json.loads(raw)
    if not isinstance(rows, list) or (not allow_empty and not rows):
        raise ValueError("expected a non-empty JSON array")
    for row in rows:
        if (not isinstance(row, dict) or positive_id(row.get("session_key")) != session
                or positive_id(row.get("driver_number")) != driver):
            raise ValueError("export must contain only the requested session and driver")
        yield row


def timings(rows):
    timed, boundaries, incomplete, seen = [], [], [], set()
    for row in rows:
        lap = positive_id(row.get("lap_number"))
        if lap in seen:
            raise ValueError("duplicate lap")
        seen.add(lap)
        duration = row.get("lap_duration")
        if duration is None:
            incomplete.append(lap)
        else:
            if type(duration) not in (int, float) or not 0 < duration <= 86400:
                raise ValueError("lap_duration must be positive seconds within a day")
            ms = int((Decimal(str(duration)) * 1000).to_integral_value(rounding=ROUND_HALF_UP))
            if not ms:
                raise ValueError("lap duration below millisecond resolution")
            timed.append(dict(lapNumber=lap, lapTimeMs=ms))
        if row.get("date_start") is not None:
            boundaries.append((timestamp(row["date_start"]), lap, duration))
    if not 1 <= len(timed) <= 500:
        raise ValueError("expected 1–500 recorded lap times")
    boundaries.sort()
    for a, b in zip(boundaries, boundaries[1:]):
        if a[0] == b[0] or a[1] >= b[1]:
            raise ValueError("ambiguous lap boundaries")
    return sorted(timed, key=lambda r: r["lapNumber"]), boundaries, sorted(incomplete)


def channel_values(row):
    values = [row.get(name) for name in ("speed", "throttle", "brake", "n_gear")]
    for value, limit in zip(values, (2000, 100, 100, 8)):
        if value is not None and (type(value) not in (int, float) or not 0 <= value <= limit):
            raise ValueError("check km/h, throttle percentage, brake and gear")
    if values[2] not in (None, 0, 100) or (values[3] is not None and type(values[3]) is not int):
        raise ValueError("expected binary brake (0/100) and integer gear")
    return None if None in values else values


def telemetry(rows, boundaries, *, include_samples=False):
    starts = [b[0] for b in boundaries]
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(FIELDS)
    counts = dict(written=0, missing=0, outside=0)
    previous = None
    for row in rows:
        values = channel_values(row)
        when = timestamp(row["date"]) if row.get("date") is not None else None
        if when is None or values is None:
            counts["missing"] += 1
            continue
        if previous is not None and when <= previous:
            raise ValueError("car_data dates must increase")
        previous = when
        index = bisect_right(starts, when) - 1
        if index >= 0:
            start, lap, duration = boundaries[index]
            if duration and (when - start).total_seconds() < duration:
                writer.writerow([lap, (when - starts[0]).total_seconds(), *values])
                counts["written"] += 1
                continue
        counts["outside"] += 1
    data = stream.getvalue().encode("utf-8")
    if len(data) > 2 * 1024 * 1024:
        raise ValueError("CSV exceeds 2 MiB, select a shorter interval")
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "validate.csv"
        path.write_bytes(data)
        samples = read_samples(path)
    return (data, counts, samples) if include_samples else (data, counts)


def convert(laps, session, driver, output, car=None, *, stints=None, weather=None, pit=None):
    positive_id(session)
    positive_id(driver)
    raw = Path(laps).read_bytes()
    digest = sha256(raw).hexdigest()
    rows = list(records(raw, session, driver))
    times, boundaries, incomplete = timings(rows)
    source = f"openf1:{session}:{driver}:{digest}"
    batch = dict(sessionId=f"openf1-{session}-{driver}", source=source, laps=times)
    query = f"?session_key={session}&driver_number={driver}"
    manifest = dict(source=source, converted_utc=datetime.now(timezone.utc).isoformat(),
                    provider="https://openf1.org/docs/", rights="Personal study only. Keep local.",
                    base_queries=["https://api.openf1.org/v1/laps" + query],
                    input_sha256={"laps": digest}, missing_duration=incomplete,
                    missing_start=[t["lapNumber"] for t in times
                                   if t["lapNumber"] not in {b[1] for b in boundaries}],
                    timing="Reported lap_duration in seconds, rounded half up to ms.")

    def read_export(name, path, params):
        raw = Path(path).read_bytes()
        manifest["input_sha256"][name] = sha256(raw).hexdigest()
        manifest["base_queries"].append("https://api.openf1.org/v1/" + name + params)
        return raw

    tyres = conditions = samples = visits = None
    if pit is not None:
        pit_raw = read_export("pit", pit, query)
        visits = pit_index(records(pit_raw, session, driver, allow_empty=True), timestamp)
    if stints is not None:
        tyres = stint_index(records(read_export("stints", stints, query), session, driver))
    if weather is not None:
        observations = json.loads(read_export("weather", weather, f"?session_key={session}"))
        if not isinstance(observations, list):
            raise ValueError("expected a weather array")
        conditions = weather_index(observations, session, timestamp)
    if car is not None:
        raw = read_export("car_data", car, query)
        data, counts, samples = telemetry(records(raw, session, driver), boundaries, include_samples=True)
        manifest.update(samples=counts, elapsed_zero_utc=boundaries[0][0].isoformat(),
                        units="s, km/h, throttle %, brake switch 0/100, gear",
                        alignment="Approximate start inclusive, duration or next start exclusive.")
    report = review(rows, times, boundaries, tyres, conditions, samples, visits)

    def encode(value):
        return (json.dumps(value, indent=2, allow_nan=False) + "\n").encode()

    outputs = {"batch.json": encode(batch), "review.json": encode(report)}
    if car is not None:
        outputs["session.csv"] = data
    manifest["output_sha256"] = {name: sha256(blob).hexdigest() for name, blob in outputs.items()}
    outputs["manifest.json"] = encode(manifest)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    for name, blob in outputs.items():
        (output / name).write_bytes(blob)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("laps", type=Path)
    parser.add_argument("session", type=int)
    parser.add_argument("driver", type=int)
    parser.add_argument("output", type=Path)
    parser.add_argument("--car", type=Path)
    parser.add_argument("--stints", type=Path, help="single-driver historical stints JSON")
    parser.add_argument("--pit", type=Path, help="single-driver historical pit visits JSON")
    parser.add_argument("--weather", type=Path, help="session weather JSON")
    args = parser.parse_args()
    try:
        print(json.dumps(convert(**vars(args)), indent=2))
    except (OSError, ValueError, OverflowError, csv.Error) as exc:
        parser.error(str(exc))
