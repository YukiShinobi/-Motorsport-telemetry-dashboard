"""Invented exports. No network or private files required."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from motorsport.openf1 import convert
from motorsport.verify import verify

IDS = dict(driver_number=7, session_key=1)
STINT = dict(IDS, stint_number=1, lap_start=1, lap_end=4, compound="SOFT", tyre_age_at_start=2)
WEATHER = dict(session_key=1, date="2024-01-01T00:00:00Z", rainfall=0, track_temperature=24.5)
CAR = dict(IDS, speed=80, brake=0, n_gear=2, throttle=30)


def lap(n, **extra):
    return dict(dict(IDS, lap_number=n, lap_duration=60, date_start=f"2024-01-01T00:0{n-1}:00Z",
                     duration_sector_1=20, duration_sector_2=20, duration_sector_3=20,
                     is_pit_out_lap=False), **extra)


def car(seconds, **extra):
    return dict(dict(CAR, date=f"2024-01-01T00:00:{seconds:02d}Z"), **extra)


class ContextTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / "converted"

    def convert(self, laps, **inputs):
        def save(name, records):
            path = self.root / name
            path.write_text(json.dumps(records))
            return path
        self.manifest = convert(save("laps", laps), 1, 7, self.output,
                                **{k: save(k, v) for k, v in inputs.items()})
        return json.loads((self.output / "review.json").read_text())

    def test_stint_boundaries_and_uncertain_age(self):
        tyres = [dict(STINT, lap_end=2), dict(STINT, stint_number=2, lap_start=4,
                                            compound="hard", tyre_age_at_start=None)]
        result = self.convert([lap(4), lap(3), lap(2), lap(1)], stints=tyres[::-1])
        a, b, c, d = [r["tyre"] for r in result["laps"]]
        self.assertEqual((a["estimated_age_laps"], b["estimated_age_laps"]), (2, 3))
        self.assertIsNone(c)
        self.assertEqual(d, dict(stint=2, compound="HARD", estimated_age_laps=None))
        digest = sha256((self.root / "stints").read_bytes()).hexdigest()
        self.assertEqual(self.manifest["input_sha256"]["stints"], digest)

    def test_latest_prior_weather_only_with_expiry(self):
        rain = dict(WEATHER, date="2024-01-01T01:01:00+01:00", rainfall=1)
        result = self.convert([lap(n) for n in range(1, 6)] + [lap(6, date_start=None)],
                              weather=[rain])
        a, b, c, d, e, f = [r["weather"] for r in result["laps"]]
        self.assertIsNone(a)
        self.assertEqual((b["rainfall"], c["age_s"], d["age_s"]), (1, 60, 120))
        self.assertIsNone(e)
        self.assertIsNone(f)
        self.assertTrue(self.manifest["base_queries"][-1].endswith("weather?session_key=1"))

    def test_out_laps_and_bad_sector_sums_stay_in_batch(self):
        rows = [lap(1, duration_sector_1=20.002), lap(2, is_pit_out_lap=True),
                lap(3, duration_sector_2=19.997), lap(4, duration_sector_3=None)]
        result = self.convert(rows, stints=[STINT], weather=[WEATHER, dict(WEATHER, date=rows[3]["date_start"])])
        self.assertEqual([r["sectors"]["status"] for r in result["laps"]],
                         ["match", "match", "mismatch", "incomplete"])
        self.assertEqual(result["laps"][2]["sectors"]["residual_ms"], -3)
        self.assertEqual(result["laps"][1]["pace_exclusions"], ["pit_out"])
        self.assertEqual(result["pace"][0]["laps"], [1])
        self.assertEqual(len(json.loads((self.output / "batch.json").read_text())["laps"]), 4)

    def test_median_separates_rain_and_unknown_pit_status(self):
        rows = [lap(1), lap(2, lap_duration=59, duration_sector_1=19), lap(3),
                lap(4, is_pit_out_lap=None)]
        result = self.convert(rows, stints=[STINT],
                              weather=[WEATHER, dict(WEATHER, date=rows[2]["date_start"], rainfall=1)])
        self.assertEqual(result["pace"], [
            dict(compound="SOFT", rainfall=0, laps=[1, 2], median_ms=59500),
            dict(compound="SOFT", rainfall=1, laps=[3], median_ms=60000)])
        self.assertEqual(result["laps"][-1]["pace_exclusions"], ["unknown_pit_status"])

    def test_partial_trace_and_missing_lap(self):
        result = self.convert([lap(1), lap(2)], car=[car(n) for n in (1, 2, 8, 9)])
        a, b = [r["trace"] for r in result["laps"]]
        self.assertEqual(a, dict(samples=4, leading_s=1, trailing_s=51, covered_s=2, internal_gaps_s=6))
        self.assertEqual(b["samples"], 0)
        self.assertIsNone(b["leading_s"])

    def test_reject_bad_context_before_creating_outputs(self):
        for options in (dict(stints=[STINT, dict(STINT, stint_number=2, lap_start=4)]),
                        dict(stints=[dict(STINT, driver_number=9)]),
                        dict(stints=[dict(STINT, tyre_age_at_start=-1)]),
                        dict(weather=[WEATHER, WEATHER]), dict(weather=[dict(WEATHER, session_key=2)]),
                        dict(weather=[dict(WEATHER, rainfall=2)]),
                        dict(weather=[dict(WEATHER, track_temperature=125)]),
                        dict(car=[car(1), car(2, speed=None, throttle=120)]),
                        dict(car=[car(1), car(2, brake=None, date="bad")])):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.convert([lap(1)], **options)
            self.assertFalse(self.output.exists())

    def test_integrity_check_detects_edits_and_missing_output(self):
        self.convert([lap(1)], car=[car(2)])
        self.assertEqual(verify(self.output), ["batch.json", "review.json", "session.csv"])
        path = self.output / "session.csv"
        path.write_bytes(path.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "session.csv"):
            verify(self.output)
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            verify(self.output)

    def test_pit_visits_and_missing_stationary_time(self):
        visits = [dict(IDS, lap_number=1, lane_duration=22.1005, stop_duration=2.3),
                  dict(IDS, lap_number=2, pit_duration=21), dict(IDS, lap_number=12)]
        result = self.convert([lap(1), lap(2), lap(3)], pit=visits, weather=[WEATHER], stints=[STINT])
        first, second, third = result["laps"]
        self.assertEqual(first["pit_visit"], dict(lane_ms=22101, stationary_ms=2300, observed_utc=None))
        self.assertEqual(second["pit_visit"]["lane_ms"], 21000)
        self.assertIsNone(second["pit_visit"]["stationary_ms"])
        self.assertIsNone(third["pit_visit"])
        self.assertEqual(result["pace"][0]["laps"], [3])
        self.assertEqual(result["unmatched_pit_laps"], [12])
        self.assertIn("pit", self.manifest["input_sha256"])
        self.assertEqual(len(json.loads((self.output / "batch.json").read_text())["laps"]), 3)

    def test_pit_unit_and_identity_checks(self):
        visit = dict(IDS, lap_number=1, lane_duration=20)
        for changes in ({"driver_number":1}, {"lane_duration":-1}, {"stop_duration":21},
                        {"pit_duration":19}, {"stop_duration":False}, {"date":"bad"}):
            with self.assertRaises(ValueError):
                self.convert([lap(1)], pit=[visit | changes])
        with self.assertRaises(ValueError):
            self.convert([lap(1)], pit=[visit, visit])
        self.assertIsNone(self.convert([lap(1)], pit=[])["laps"][0]["pit_visit"])

    def test_raw_check_requires_every_input(self):
        self.convert([lap(1)], pit=[], car=[car(2)])
        inputs = dict(laps=self.root/"laps", pit=self.root/"pit", car_data=self.root/"car")
        self.assertIn("session.csv", verify(self.output, inputs=inputs))
        with self.assertRaisesRegex(ValueError, "exactly"):
            verify(self.output, inputs={"laps":inputs["laps"]})
        inputs["pit"].write_text("[ ]")
        with self.assertRaisesRegex(ValueError, "raw pit"):
            verify(self.output, inputs=inputs)


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def folder(self, driver, rows, session=1, compound="SOFT"):
        folder = self.root / f"{session}-{driver}"
        def save(name, data):
            path = self.root / name
            path.write_text(json.dumps(data))
            return path
        ids = dict(session_key=session, driver_number=driver)
        convert(save("laps", [row | ids for row in rows]), session, driver, folder,
                stints=save("tyres", [dict(STINT, compound=compound) | ids]),
                weather=save("weather", [dict(WEATHER, session_key=session)]))
        return folder

    def test_paired_sector_times_and_composite_provenance(self):
        from motorsport.compare import compare
        a = self.folder(7, [lap(1), lap(2), lap(3, is_pit_out_lap=True)])
        b = self.folder(8, [lap(1, duration_sector_1=19, lap_duration=59),
                            lap(2, duration_sector_3=19.5, lap_duration=59.501)])
        result = compare(a, b)
        first, second = result["pairs"]
        self.assertEqual(first["sector_delta_ms"], [-1000, 0, 0])
        self.assertEqual(second["residual_ms"], 1)
        self.assertEqual(result["median_delta_ms"], -749.5)
        self.assertEqual(result["excluded"][0]["reasons"], dict(baseline=["pit_out"], candidate=["missing"]))
        ideal, = result["composites"]["openf1-1-8"]
        self.assertEqual((ideal["best_ms"], ideal["composite_ms"]), (59000, 58500))
        self.assertEqual([s["lap"] for s in ideal["sectors"]], [1,1,2])

    def test_mismatched_conditions_sources_and_sessions(self):
        from motorsport.compare import compare
        a = self.folder(7, [lap(1)])
        b = self.folder(8, [lap(1)], compound="HARD")
        self.assertIsNone(compare(a,b)["median_delta_ms"])
        for other in (a, self.folder(8, [lap(1)], session=2)):
            with self.assertRaises(ValueError):
                compare(a,other)
        (b/"review.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "review.json"):
            compare(a,b)
