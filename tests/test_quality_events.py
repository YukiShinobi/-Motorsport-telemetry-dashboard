import tempfile
import unittest
from pathlib import Path

from motorsport.events import braking_zones, gear_shifts
from motorsport.compare_report import compare
from motorsport.provenance import audit_manifest
from motorsport.quality import audit
from motorsport.telemetry import read_samples


class QualityEventTests(unittest.TestCase):
    def setUp(self):
        self.rows = [{"lap": 1, "elapsed_s": 0.0, "speed_kph": 200.0, "throttle_pct": 50.0, "brake_pct": 0.0, "gear": 4},
                     {"lap": 1, "elapsed_s": 0.5, "speed_kph": 150.0, "throttle_pct": 0.0, "brake_pct": 80.0, "gear": 3},
                     {"lap": 1, "elapsed_s": 2.0, "speed_kph": 120.0, "throttle_pct": 0.0, "brake_pct": 60.0, "gear": 3},
                     {"lap": 2, "elapsed_s": 2.5, "speed_kph": 210.0, "throttle_pct": 100.0, "brake_pct": 0.0, "gear": 4}]

    def test_quality_reports_long_gaps_without_rejecting_trace(self):
        result = audit(self.rows)
        self.assertEqual(result["long_gap_count"], 1)
        self.assertFalse(result["usable"])
        self.assertEqual(result["lap_sample_counts"], {1: 3, 2: 1})

    def test_events(self):
        self.assertEqual(braking_zones(self.rows), [{"start_s": .5, "end_s": 2.0, "peak_brake_pct": 80.0}])
        self.assertEqual(gear_shifts(self.rows), [{"at_s": .5, "from": 4, "to": 3, "direction": "down"},
                                                   {"at_s": 2.5, "from": 3, "to": 4, "direction": "up"}])

    def test_provenance_hash(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); source = root / "laps.json"; source.write_text("[]")
            import hashlib, json
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"source":"openf1:1:1:x", "converted_utc":"now", "provider":"https://openf1.org/docs/", "rights":"study", "base_queries":["https://api.openf1.org/v1/laps"], "input_sha256":{"laps":digest}}))
            self.assertEqual(audit_manifest(manifest, [("laps", source)])["verified_inputs"]["laps"], digest)

    def test_compare_report_flags_coverage_caveat(self):
        row = {"lap": 1, "sample_mean_speed_kph": 100, "time_mean_speed_kph": 90,
               "covered_s": 4, "excluded_gaps": 1}
        result = compare(row, dict(row, lap=2, excluded_gaps=0))
        self.assertTrue(result["coverage_warning"])
        self.assertEqual(result["time_mean_delta_kph"], 0)


if __name__ == "__main__":
    unittest.main()
