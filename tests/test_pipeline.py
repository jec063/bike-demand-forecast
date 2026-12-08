from datetime import datetime, timedelta
import unittest

import duckdb

from pipeline import build_panel, initialize, run_sql


class HourlyDeparturesTest(unittest.TestCase):
    def setUp(self):
        self.con = duckdb.connect()
        self.addCleanup(self.con.close)
        self.con.execute("SET TimeZone = 'UTC'")
        initialize(self.con)

        rows = []
        for label, hour, station_a_count, skipped_bin in [
            ("history", datetime(2025, 8, 25, 9), 2, None),
            ("incomplete", datetime(2025, 8, 25, 10), 1, 55),
            ("history_zero", datetime(2025, 8, 25, 11), 0, None),
            ("first", datetime(2025, 9, 1, 9), 5, None),
            ("second", datetime(2025, 9, 1, 10), 1, None),
            ("third", datetime(2025, 9, 1, 11), 2, None),
            ("future", datetime(2025, 9, 8, 9), 9, None),
        ]:
            rows.extend(
                (f"{label}-B-{minute}", hour + timedelta(minutes=minute), "B", "Station B")
                for minute in range(0, 60, 5)
                if minute != skipped_bin
            )
            rows.extend(
                (f"{label}-A-{i}", hour + timedelta(minutes=54 if skipped_bin == 55 else 59, seconds=i), "007.10", "Station A")
                for i in range(station_a_count)
            )
        rows += [
            ("missing-id", datetime(2025, 9, 1, 9, 57), None, None),
            ("holdout-only", datetime(2025, 9, 1, 9, 15), "C", "New Station"),
        ]
        self.con.executemany(
            "INSERT INTO archive_rides (ride_id, started_at, station_id, station_name) VALUES (?, ?, ?, ?)",
            rows,
        )
        self.con.execute("UPDATE archive_rides SET ended_at = started_at + INTERVAL '10 minutes'")
        run_sql(self.con, "aggregate.sql")
        # One later archive contributes to a bin already present from an earlier archive.
        self.con.execute("DELETE FROM archive_rides")
        self.con.execute("""
            INSERT INTO archive_rides (ride_id, started_at, ended_at, station_id, station_name)
            VALUES ('spill', TIMESTAMP '2025-09-01 09:59:59',
                    TIMESTAMP '2025-09-01 10:15:00', '007.10', 'Station A')
        """)
        run_sql(self.con, "aggregate.sql")
        build_panel(self.con)

    def test_counts_departures_by_station_and_local_hour(self):
        actual = self.con.execute("""
            SELECT departures, hour_instant::TIMESTAMP, count_available_at::TIMESTAMP
            FROM hourly_departures
            WHERE station_id = '007.10' AND hour_local = TIMESTAMP '2025-09-01 09:00'
        """).fetchone()
        self.assertEqual(actual, (6, datetime(2025, 9, 1, 13), datetime(2025, 9, 1, 14, 15)))
        self.assertEqual(self.con.execute("""
            SELECT station_id, selection_departures FROM selected_stations ORDER BY station_id
        """).fetchall(), [("007.10", 2), ("B", 24)])

    def test_zero_counts_require_coverage(self):
        actual = self.con.execute("""
            SELECT hour_local, departures FROM hourly_departures
            WHERE station_id = '007.10' AND hour_local::DATE = DATE '2025-08-25'
            ORDER BY hour_local
        """).fetchall()
        self.assertEqual(actual, [(datetime(2025, 8, 25, 9), 2), (datetime(2025, 8, 25, 11), 0)])

    def test_lag_excludes_a_count_with_a_trip_still_in_progress(self):
        self.con.execute("""
            UPDATE hourly_departures
            SET count_available_at = TIMESTAMPTZ '2025-09-01 13:01:00+00'
            WHERE station_id = '007.10' AND hour_local = TIMESTAMP '2025-08-25 09:00'
        """)
        self.con.execute("DROP TABLE holdout_predictions")
        run_sql(self.con, "baseline.sql", {
            "holdout_start": datetime(2025, 9, 1), "end_date": datetime(2025, 10, 1)
        })
        self.assertIsNone(self.con.execute("""
            SELECT prediction FROM holdout_predictions
            WHERE station_id = '007.10' AND hour_local = TIMESTAMP '2025-09-01 09:00'
        """).fetchone()[0])

    def test_lag_points_backward_and_accepts_verified_history(self):
        actual = self.con.execute("""
            SELECT hour_local, actual, prediction, source_hour_local,
                   source_count_available_at <= hour_instant AS was_observable
            FROM holdout_predictions
            WHERE station_id = '007.10'
            ORDER BY hour_local
        """).fetchall()
        self.assertEqual(actual, [
            (datetime(2025, 9, 1, 9), 6, 2, datetime(2025, 8, 25, 9), True),
            (datetime(2025, 9, 1, 10), 1, None, None, None),
            (datetime(2025, 9, 1, 11), 2, 0, datetime(2025, 8, 25, 11), True),
            (datetime(2025, 9, 8, 9), 9, 6, datetime(2025, 9, 1, 9), True),
        ])


if __name__ == "__main__":
    unittest.main()
