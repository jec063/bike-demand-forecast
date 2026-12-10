"""Check the published October replay without needing trip archives."""

import json
from datetime import date
from math import isfinite
from pathlib import Path
from statistics import mean
import unittest

SNAPSHOT = Path(__file__).resolve().parents[1] / "dashboard" / "october.json"
GAP_HOURS = {(date(2025, 10, 20), 3), (date(2025, 10, 20), 4)}
UNAVAILABLE_LAGS = {(date(2025, 10, 27), 3), (date(2025, 10, 27), 4)}
TIME_GROUPS = {
    "Weekday AM commute": lambda day, hour: day.weekday() < 5 and 7 <= hour < 10,
    "Weekday PM commute": lambda day, hour: day.weekday() < 5 and 16 <= hour < 19,
    "Weekday outside commute": (
        lambda day, hour: day.weekday() < 5 and not (7 <= hour < 10 or 16 <= hour < 19)
    ),
    "Weekend": lambda day, hour: day.weekday() >= 5,
}


class DashboardSnapshotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        cls.dates = tuple(date.fromisoformat(day) for day in cls.data["dates"])
        cls.rows = [
            (day, hour, row)
            for station in cls.data["stations"]
            for day, values in zip(cls.dates, station["days"], strict=True)
            for hour, row in enumerate(values)
            if row is not None
        ]

    def test_station_hour_grid_preserves_gaps_and_missing_baselines(self):
        self.assertEqual(self.dates, tuple(date(2025, 10, day) for day in range(1, 32)))
        stations = self.data["stations"]
        self.assertEqual(len(stations), 10)
        self.assertEqual(len({station["id"] for station in stations}), 10)
        for station in stations:
            with self.subTest(station=station["id"]):
                gaps = set()
                unavailable = set()
                for day, hours in zip(self.dates, station["days"], strict=True):
                    self.assertEqual(len(hours), 24)
                    for hour, row in enumerate(hours):
                        if row is None:
                            gaps.add((day, hour))
                            continue
                        actual, prediction, baseline, scaled_low, scaled_high, pooled_low, pooled_high = row
                        self.assertIs(type(actual), int)
                        self.assertGreaterEqual(actual, 0)
                        if baseline is None:
                            unavailable.add((day, hour))
                        else:
                            self.assertIs(type(baseline), int)
                            self.assertGreaterEqual(baseline, 0)
                        self.assertTrue(all(isfinite(value) for value in
                                            (prediction, scaled_low, scaled_high, pooled_low, pooled_high)))
                        self.assertTrue(0 <= scaled_low <= prediction <= scaled_high)
                        self.assertTrue(0 <= pooled_low <= prediction <= pooled_high)
                self.assertEqual(gaps, GAP_HOURS)
                self.assertEqual(unavailable, UNAVAILABLE_LAGS)

    def test_scoring_reproduces_the_published_october_comparison(self):
        summary = self.data["summary"]
        self.assertEqual(summary["scored"], len(self.rows))
        self.assertEqual(len(self.rows), 7_420)
        self.assertEqual(summary["excludedHours"], len(GAP_HOURS))
        self.assertEqual(self.data["targetCoverage"], 0.90)

        paired = [(actual, prediction, baseline)
                  for _, _, (actual, prediction, baseline, *_) in self.rows if baseline is not None]
        self.assertEqual(summary["matchedHours"], len(paired))
        self.assertEqual(len(paired), 7_400)
        all_mae = mean(abs(row[0] - row[1]) for _, _, row in self.rows)
        paired_mae = mean(abs(actual - prediction) for actual, prediction, _ in paired)
        baseline_mae = mean(abs(actual - baseline) for actual, _, baseline in paired)
        self.assertAlmostEqual(summary["forecastMae"], all_mae, places=10)
        self.assertAlmostEqual(summary["matchedForecastMae"], paired_mae, places=10)
        self.assertAlmostEqual(summary["weeklyMae"], baseline_mae, places=10)
        self.assertEqual((round(all_mae, 2), round(paired_mae, 2), round(baseline_mae, 2)),
                         (4.93, 4.94, 7.84))

    def test_coverage_and_width_match_each_method_and_time_group(self):
        stats = self.data["summary"]["intervals"]
        groups = {"Overall": [row for _, _, row in self.rows]}
        for label, belongs in TIME_GROUPS.items():
            groups[label] = [row for day, hour, row in self.rows if belongs(day, hour)]

        for method, lower_index in (("scaled", 3), ("pooled", 5)):
            for group, rows in groups.items():
                with self.subTest(method=method, group=group):
                    upper_index = lower_index + 1
                    coverage = mean(row[lower_index] <= row[0] <= row[upper_index] for row in rows)
                    width = mean(row[upper_index] - row[lower_index] for row in rows)
                    self.assertAlmostEqual(stats[method][group]["coverage"], coverage, places=10)
                    self.assertAlmostEqual(stats[method][group]["meanWidth"], width, places=10)

        self.assertEqual(round(100 * stats["scaled"]["Overall"]["coverage"], 1), 91.0)
        self.assertEqual(round(100 * stats["pooled"]["Overall"]["coverage"], 1), 91.8)
