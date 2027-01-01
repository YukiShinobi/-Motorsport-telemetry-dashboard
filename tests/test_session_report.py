import hashlib
import tempfile
import unittest
from pathlib import Path

from motorsport.session_report import from_file, report


class SessionReportTests(unittest.TestCase):
    def rows(self, laps=(1, 2)):
        return [{"lap": lap, "elapsed_s": i, "speed_kph": 36, "throttle_pct": 50,
                 "brake_pct": 0, "gear": 2} for i, lap in enumerate(laps)]

    def test_missing_laps_and_quality_are_explicit(self):
        result = report(self.rows((1, 3)), "synthetic")
        self.assertEqual(result["missing_laps"], [2])
        self.assertEqual(result["quality"], "poor")
        self.assertEqual(result["schema"], "telemetry-session-report.v1")

    def test_digest_is_reproducible_and_source_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "session.csv"
            path.write_text("lap,elapsed_s,speed_kph,throttle_pct,brake_pct,gear\n1,0,36,50,0,2\n")
            result = from_file(path, "OpenF1 export")
            self.assertEqual(result["source"], "OpenF1 export")
            self.assertEqual(result["input_sha256"], hashlib.sha256(path.read_bytes()).hexdigest())

    def test_empty_gap_free_single_sample_is_good(self):
        result = report(self.rows((7,)), "synthetic")
        self.assertEqual(result["lap_start"], 7)
        self.assertEqual(result["lap_end"], 7)
        self.assertEqual(result["quality"], "good")


if __name__ == "__main__":
    unittest.main()
