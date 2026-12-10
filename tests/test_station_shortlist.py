import json
import unittest

from station_shortlist import REPORT, SNAPSHOT, StationHour, matched_hours, report, result_row, shortlist


class StationShortlistTests(unittest.TestCase):
    def test_ranking_uses_only_forecast_and_stable_station_id(self):
        rows = [StationHour("B", "Second", 99, 2, 1),
                StationHour("A", "First", 1, 2, 3)]
        self.assertEqual(shortlist(rows, "boosted", 1), [rows[1]])
        self.assertEqual(result_row("All", [(None, rows)], 1),
                         "| All | 1 | 1 | 1.0% | 1.0% | 98.00 | 98.00 |")

    def test_missing_candidate_or_weekly_score_excludes_whole_hour(self):
        full = [0, 0.5, 0]
        snapshot = {"dates": ["2025-10-01"], "stations": [
            {"id": "A", "name": "A", "days": [[full] * 24]},
            {"id": "B", "name": "B", "days": [[None, [0, 1, None]] + [full] * 22]},
        ]}
        hours, missing_counts, missing_weekly = matched_hours(snapshot)
        self.assertEqual((len(hours), missing_counts, missing_weekly), (22, 1, 1))

    def test_published_report_reproduces(self):
        self.assertEqual(report(json.loads(SNAPSHOT.read_text())), REPORT.read_text())
