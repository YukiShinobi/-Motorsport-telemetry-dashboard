"""Synthetic records only, including deliberately missing channels."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from motorsport.openf1 import convert
from motorsport.telemetry import read_samples

IDS = dict(session_key=42, driver_number=2)
LAP = dict(IDS, lap_number=1, date_start="2024-01-01T00:00:00Z", lap_duration=80.1235)
CAR = dict(IDS, date="2024-01-01T01:00:01+01:00", speed=180, throttle=80, brake=0, n_gear=4)


class ImportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "converted"

    def run_case(self, laps, cars=None):
        def save(name, values):
            path = self.root / name
            path.write_text(json.dumps(values))
            return path
        return convert(save("laps", laps), 42, 2, self.out,
                       save("cars", cars) if cars is not None else None)

    def test_real_duration_contract_even_without_samples(self):
        info = self.run_case([dict(LAP, date_start=None), dict(LAP, lap_number=2, lap_duration=None)])
        batch = json.loads((self.out / "batch.json").read_text())
        self.assertEqual(batch["laps"], [{"lapNumber":1, "lapTimeMs":80124}])
        self.assertEqual(batch["sessionId"], "openf1-42-2")
        self.assertEqual(info["missing_duration"], [2])
        self.assertEqual(info["missing_start"], [1])
        self.assertEqual(batch["source"], "openf1:42:2:" + hashlib.sha256((self.root/"laps").read_bytes()).hexdigest())
        self.assertFalse((self.out/"session.csv").exists())
        with self.assertRaises(FileExistsError):
            self.run_case([LAP])

    def test_boundary_clipping_and_missing_samples(self):
        second = dict(LAP, lap_number=2, date_start="2024-01-01T00:01:20Z", lap_duration=10)
        meta = self.run_case([second, LAP], [CAR, dict(CAR, brake=None),
            dict(CAR, date=second["date_start"], brake=100), dict(CAR, date="2024-01-01T00:01:30Z")])
        data = read_samples(self.out/"session.csv")
        self.assertEqual([(r["lap"],r["elapsed_s"],r["brake_pct"]) for r in data], [(1,1,0),(2,80,100)])
        self.assertEqual(meta["samples"], dict(written=2, missing=1, outside=1))
        self.assertEqual(meta, json.loads((self.out/"manifest.json").read_text()))

    def test_missing_duration_blocks_cross_lap_assignment(self):
        unknown = dict(LAP, lap_number=2, date_start="2024-01-01T00:01:20Z", lap_duration=None)
        result = self.run_case([LAP, unknown], [CAR, dict(CAR, date=unknown["date_start"])])
        self.assertEqual(result["samples"]["outside"], 1)

    def test_bad_inputs_never_publish(self):
        cases = [([LAP, LAP], [CAR]), ([LAP], [CAR, CAR]), ([LAP], [dict(CAR, speed=None)])]
        for change in (dict(lap_duration=0), dict(driver_number=5), dict(date_start="2024-01-01T00:00:00")):
            cases.append(([dict(LAP, **change)], [CAR]))
        for change in (dict(speed=-1), dict(speed="110 mph"), dict(throttle=101), dict(brake=1),
                       dict(n_gear=2.5), dict(speed=float("inf")), dict(session_key=7)):
            cases.append(([LAP], [dict(CAR, **change)]))
        for laps, cars in cases:
            with self.subTest(laps=laps,cars=cars), self.assertRaises(ValueError):
                self.run_case(laps, cars)
            self.assertFalse(self.out.exists())
