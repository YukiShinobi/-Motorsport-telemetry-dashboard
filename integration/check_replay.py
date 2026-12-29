"""Rehearse the OpenF1 fixture → replay → C++ and Python review contract."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from motorsport.openf1 import convert
from motorsport.dashboard import Handler as DashboardHandler
from motorsport.telemetry import read_samples


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def synthetic_inputs(root):
    ids = {"session_key": 42, "driver_number": 7}
    laps = [
        dict(ids, lap_number=1, date_start="2024-01-01T00:00:00Z", lap_duration=8),
        dict(ids, lap_number=2, date_start="2024-01-01T00:00:08Z", lap_duration=5),
    ]
    # Include a missing brake value, a gap longer than one second and a sample
    # exactly at the end of the final timed lap.
    cars = [
        dict(ids, date=f"2024-01-01T01:00:{seconds}+01:00",
             speed=speed, brake=brake, throttle=60, n_gear=4)
        for seconds, speed, brake in [
            ("00", 36, 0), ("00.5", 72, 100), ("02", 60, None),
            ("04", 36, 0), ("04.5", 36, 0), ("08", 90, 0),
            ("08.5", 90, 0), ("13", 90, 0),
        ]
    ]
    lap_path, car_path = root / "laps.json", root / "cars.json"
    lap_path.write_text(json.dumps(laps), encoding="utf-8")
    car_path.write_text(json.dumps(cars), encoding="utf-8")
    return lap_path, car_path


@contextmanager
def local_server(handler, recording=None):
    from http.server import ThreadingHTTPServer

    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        if recording is not None:
            server.recording = recording
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def read_event(response):
    event = {}
    while line := response.readline(4096):
        line = line.decode("utf-8").rstrip("\r\n")
        if not line:
            if event:
                return event
            continue
        field, _, value = line.partition(":")
        if field in {"id", "data", "event"}:
            event[field] = value.lstrip(" ")
    return event or None


def replay_round_trip(base, expected):
    opener = build_opener(ProxyHandler({}))
    with opener.open(base + "/meta", timeout=4) as response:
        session = json.load(response)["session"]

    def stream(cursor):
        query = urlencode({"session": session, "after": 0, "rate": 10})
        headers = {} if cursor is None else {"Last-Event-ID": cursor}
        return opener.open(Request(f"{base}/events?{query}", headers=headers), timeout=4)

    with stream(None) as response:
        check(response.headers.get_content_type() == "text/event-stream", "unexpected replay content type")
        first = [read_event(response), read_event(response)]
    check([event["id"] for event in first] == ["1", "2"], "initial stream did not yield IDs 1 and 2")
    with stream(first[-1]["id"]) as response:
        rest = [read_event(response) for _ in range(len(expected) - len(first))]
        check(read_event(response) == {"event": "complete", "data": "{}"}, "missing completion event")
        check(read_event(response) is None, "unexpected event after completion")
    ids = [int(event["id"]) for event in first + rest]
    check(ids == list(range(1, len(expected) + 1)), "resume repeated or dropped a sample")
    check([json.loads(event["data"]) for event in first + rest] == expected, "replay changed the converted samples")

    try:
        with opener.open(base + "/session.csv?session=stale", timeout=4):
            raise AssertionError("stale download was accepted")
    except HTTPError as error:
        with error:
            check(error.code == 409, "stale download should return HTTP 409")

    with opener.open(base + "/session.csv?" + urlencode({"session": session}), timeout=4) as response:
        return response.read(), ids


def rehearse(replay_checkout, engine):
    sys.path.insert(0, str(replay_checkout))
    from replay import Handler
    from recording import Recording

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        laps, cars = synthetic_inputs(root)
        converted = root / "converted"
        manifest = convert(laps, 42, 7, converted, cars)
        check(manifest["samples"] == {"written": 6, "missing": 1, "outside": 1},
              "conversion lost coverage accounting")
        source = converted / "session.csv"
        expected = read_samples(source)
        with local_server(Handler, Recording.load(source)) as server:
            downloaded, ids = replay_round_trip(server, expected)
        check(downloaded == source.read_bytes(), "download changed the original CSV")
        export = root / "replayed.csv"
        export.write_bytes(downloaded)
        with local_server(DashboardHandler) as dashboard:
            upload = Request(dashboard + "/api/import", data=downloaded, headers={"Content-Type": "text/csv"})
            with build_opener(ProxyHandler({})).open(upload, timeout=4) as response:
                imported = json.load(response)
        check(imported["samples"] == expected, "dashboard import changed the replayed samples")
        python_result = imported["laps"]
        cpp_result = json.loads(subprocess.check_output([engine, export], timeout=10))
        check(len(cpp_result) == len(python_result), "engine lap counts differ")
        for cpp, python in zip(cpp_result, python_result):
            for key, value in python.items():
                actual = cpp[key]
                equal = actual is None if value is None else (
                    actual is not None and math.isclose(actual, value, rel_tol=1e-10, abs_tol=1e-9)
                )
                check(equal, f"engine mismatch on lap {python['lap']}: {key}")
        first = python_result[0]
        check(first["excluded_gaps"] == 1 and first["covered_s"] == 1
              and math.isclose(first["estimated_distance_m"], 12.5),
              "the long gap must contribute neither covered time nor distance")
        return {
            "converted_samples": manifest["samples"],
            "event_ids_after_reconnect": ids,
            "csv_sha256": sha256(downloaded).hexdigest(),
            "lap_1_distance_m": first["estimated_distance_m"],
            "lap_1_covered_s": first["covered_s"],
            "engine_laps_checked": len(python_result),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay_checkout", type=Path)
    parser.add_argument("cpp_executable", type=Path)
    args = parser.parse_args()
    if not (args.replay_checkout / "replay.py").is_file():
        parser.error("replay_checkout must contain the Live-telemetry-system replay.py")
    print(json.dumps(rehearse(args.replay_checkout.resolve(), args.cpp_executable.resolve()), indent=2))


if __name__ == "__main__":
    main()
