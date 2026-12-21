"""Cross-check the C++ CLI against the dashboard's Python reader from the project root."""
import json
import math
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from motorsport.telemetry import FIELDS, read_samples, summarize

HEADER = ",".join(FIELDS) + "\n"
PROGRAM = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "telemetry"


def compare(path):
    data = json.loads(subprocess.check_output([PROGRAM, path], timeout=20))
    expected = summarize(read_samples(path))
    if len(data) != len(expected):
        raise AssertionError("lap count differs")
    for actual, ref in zip(data, expected):
        if actual.keys() != ref.keys():
            raise AssertionError((actual.keys(), ref.keys()))
        for key, value in ref.items():
            if value is None and actual[key] is None:
                continue
            if not math.isclose(actual[key], value, rel_tol=1e-10, abs_tol=1e-9):
                raise AssertionError((key, value, actual[key]))
    return data


class EngineTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name) / "input.csv"

    def run_csv(self, body):
        self.path.write_text(HEADER + body)
        return compare(self.path)

    def test_fixtures(self):
        for name in ("tiny.csv", "session.csv"):
            with self.subTest(name=name):
                compare(ROOT / "data" / name)

    def test_constant_speed(self):
        result, = self.run_csv("1,0,36,10,0,2\n1,1,36,10,0,2\n")
        self.assertAlmostEqual(result["estimated_distance_m"], 10.0)

    def test_variable_speed(self):
        result, = self.run_csv("1,0,0,0,0,0\n1,0.5,36,10,0,2\n1,1.5,72,10,0,3\n")
        self.assertAlmostEqual(result["estimated_distance_m"], 17.5)

    def test_time_mean_on_irregular_grid(self):
        first, empty = self.run_csv("1,0,0,0,0,0\n1,0.5,36,0,0,2\n1,1.5,72,0,0,3\n2,2,12,0,0,1\n")
        self.assertAlmostEqual(first["time_mean_speed_kph"], 42)
        self.assertEqual(first["sample_mean_speed_kph"], 36)
        self.assertIsNone(empty["time_mean_speed_kph"])

    def test_missing_interval(self):
        result, = self.run_csv("1,0,36,10,0,2\n1,1,36,10,0,2\n1,4,36,10,0,2\n1,5,36,10,0,2\n")
        self.assertEqual(result["excluded_gaps"], 1)
        self.assertEqual(result["covered_s"], 2)
        self.assertEqual(result["sample_span_s"], 5)
        self.assertAlmostEqual(result["estimated_distance_m"], 20)

    def test_lap_boundary(self):
        rows = self.run_csv("1,0,36,10,0,2\n2,0.5,36,10,0,2\n")
        self.assertEqual([row["estimated_distance_m"] for row in rows], [0, 0])

    def test_pedal_time_and_continuity(self):
        a, b = self.run_csv("1,0,110,100,0,2\n1,.5,120,100,100,3\n1,.75,95,0,0,3\n"
                            "1,1.75,90,0,100,2\n1,4,30,100,0,1\n1,5,35,0,0,1\n2,5.5,60,0,0,4\n")
        self.assertEqual((a["full_throttle_s"], a["braking_s"], a["coasting_s"]), (1.5, .25, 1))
        self.assertEqual(a["longest_run_s"], 1.75)
        self.assertEqual(b["longest_run_s"], 0)
        self.assertEqual(b["coasting_s"], 0)

    def test_transitions_skip_neutral_gaps_and_lap_changes(self):
        a, b = self.run_csv("1,0,80,0,0,2\n1,1,90,0,0,4\n1,2,70,0,0,3\n1,3,0,0,0,0\n"
                            "1,4,10,0,0,1\n1,6,90,0,0,3\n2,6.1,90,0,0,4\n")
        self.assertEqual((a["up_transitions"], a["down_transitions"]), (1, 1))
        self.assertEqual(b["up_transitions"], 0)

    def test_bom_and_ambiguous_numeric_formats(self):
        self.path.write_text("\ufeff" + HEADER + "1,0,36,10,0,1\n", encoding="utf8")
        self.assertEqual(compare(self.path)[0]["samples"], 1)
        for number in ("1_0", "１２"):
            self.path.write_text(HEADER + f"1,0,{number},10,0,1\n", encoding="utf8")
            with self.assertRaises(ValueError):
                read_samples(self.path)
            self.assertNotEqual(subprocess.run([PROGRAM, self.path], capture_output=True).returncode, 0)

    def test_brake_distance_uses_left_state_only_on_covered_intervals(self):
        a, b = self.run_csv("1,0,72,0,10,2\n1,.5,36,0,0,2\n1,1,36,0,100,2\n"
                            "1,3,0,0,100,1\n2,3.5,72,0,0,2\n")
        self.assertAlmostEqual(a["braking_distance_m"], 7.5)
        self.assertEqual(b["braking_distance_m"], 0)

    def test_signed_acceleration_range_skips_tiny_intervals_and_gaps(self):
        a, b = self.run_csv("1,0,36,0,0,2\n1,.5,54,0,0,2\n1,1.5,36,0,0,2\n"
                            "1,4,200,0,0,2\n2,5,18,0,0,2\n2,5.001,90,0,0,2\n")
        self.assertEqual((a["min_accel_mps2"], a["max_accel_mps2"]), (-5, 10))
        self.assertIsNone(b["min_accel_mps2"])
        self.assertIsNone(b["max_accel_mps2"])

    def test_generated(self):
        rng = random.Random(42)
        body = "".join(f"{i//250+1},{i/4},{rng.random()*315:.6f},10,0,{rng.randrange(9)}\n"
                       for i in range(2500))
        self.assertEqual(len(self.run_csv(body)), 10)

    def test_invalid_input_has_no_partial_output(self):
        good = HEADER + "1,0,10,0,10,1\n2,1,15,30,0,1\n"
        cases = ["", HEADER, "wrong\n", good + '"2,2,95,10,10,2\n']
        for row in ["1,2,80,10,10,2", "2,1,80,10,10,2", "2,2,80,10,10,2,9",
                    "2,2,80,10,10", "2,2,nan,10,10,2", "2,2,inf,10,10,2",
                    "2,2,80,-10,10,2", "2,2,80,10,101,2", "2,2,80,10,10,8.5",
                    "2,2,80km,10,10,2", "2,2,-1,10,10,2", "2,2,2001,10,10,2",
                    "2,2,10,10,10,", "2.1,2,80,10,10,2", "2,2,80,10,10,9"]:
            cases.append(good + row + "\n")
        for content in cases:
            with self.subTest(content=content):
                self.path.write_text(content)
                proc = subprocess.run([PROGRAM, self.path], capture_output=True, timeout=5)
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stdout, b"")
                self.assertIn(b"Line", proc.stderr)

    def test_numeric_quotes_crlf(self):
        self.path.write_bytes((HEADER + '1,0,"36",10,0,1\n').replace("\n", "\r\n").encode())
        self.assertEqual(compare(self.path)[0]["min_speed_kph"], 36)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
