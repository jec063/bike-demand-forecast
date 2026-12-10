from datetime import datetime
import unittest

from dashboard.build_data import export_data


class DashboardExportTest(unittest.TestCase):
    def setUp(self):
        first = datetime(2025, 10, 1, 7)
        last = datetime(2025, 10, 1, 9)
        self.rows = [
            ("A", "A Station", first, 2, 1, 1.75, 1, 2, 1, 3),
            ("B", "B Station", first, 0, 1, 2.0, 1, 3, 0, 4),
            ("A", "A Station", last, 3, None, 2.50, 1, 4, 0, 5),
            ("B", "B Station", last, 4, 3, 3.0, 2, 3, 1, 5),
        ]

    def test_export_preserves_zero_and_keeps_uncovered_hour_missing(self):
        result = export_data(self.rows)
        day_a = result["stations"][0]["days"][0]
        day_b = result["stations"][1]["days"][0]
        self.assertIsNone(day_a[8])
        self.assertIsNone(day_b[8])
        self.assertEqual(day_b[7][0], 0)
        self.assertIsNone(day_a[9][2])
        self.assertEqual(result["summary"]["excludedHours"], 742)

    def test_summary_uses_paired_comparison_and_inclusive_bounds(self):
        summary = export_data(self.rows)["summary"]
        self.assertEqual(summary["scored"], 4)
        self.assertEqual(summary["matchedHours"], 3)
        self.assertAlmostEqual(summary["matchedForecastMae"], (0.25 + 2 + 1) / 3)
        self.assertEqual(summary["weeklyMae"], 1)
        self.assertEqual(summary["intervals"]["scaled"]["Overall"]["coverage"], 0.5)
        self.assertEqual(summary["intervals"]["pooled"]["Weekday AM commute"]["coverage"], 1)

    def test_incomplete_and_duplicate_station_rows_fail_the_export(self):
        with self.assertRaisesRegex(ValueError, "one row per station"):
            export_data(self.rows[:-1])
        with self.assertRaisesRegex(ValueError, "Conflicting values"):
            export_data(self.rows + self.rows[:1])


if __name__ == "__main__":
    unittest.main()
