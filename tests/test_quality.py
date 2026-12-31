import unittest
from motorsport.quality import audit


class QualityAuditTests(unittest.TestCase):
    def test_reports_distinct_operational_findings(self):
        rows = [
            dict(lap=1, elapsed_s=0.0, speed_kph=100, throttle_pct=50, brake_pct=20),
            dict(lap=1, elapsed_s=0.5, speed_kph=110, throttle_pct=0, brake_pct=0),
            dict(lap=3, elapsed_s=3.0, speed_kph=250, throttle_pct=20, brake_pct=20),
        ]
        report = audit(rows)
        self.assertEqual(report["status"], "review")
        self.assertEqual(report["counts"], {
            "boundary_gap": 1, "control_overlap": 2, "lap_skip": 1,
            "missing_coverage": 1, "speed_step": 1})
        self.assertEqual(report["findings"][0]["row"], 0)

    def test_clean_trace_is_not_mutated(self):
        rows = [dict(lap=1, elapsed_s=0.0, speed_kph=100,
                     throttle_pct=80, brake_pct=0),
                dict(lap=1, elapsed_s=0.5, speed_kph=105,
                     throttle_pct=80, brake_pct=0)]
        self.assertEqual(audit(rows)["status"], "clean")
        self.assertEqual(rows[0]["speed_kph"], 100)

    def test_thresholds_are_validated_and_exposed(self):
        with self.assertRaises(ValueError):
            audit([dict(lap=1, elapsed_s=0, speed_kph=1,
                        throttle_pct=0, brake_pct=0)], max_gap_s=0)
        report = audit([dict(lap=1, elapsed_s=0, speed_kph=1,
                             throttle_pct=0, brake_pct=0)], max_gap_s=2)
        self.assertEqual(report["assumptions"]["max_gap_s"], 2)


if __name__ == "__main__":
    unittest.main()
