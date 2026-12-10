from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import duckdb

from latency import DELAY_HOURS, run_latency
from pipeline import run_sql


class LatencyReplayTest(unittest.TestCase):
    def test_all_scenarios_keep_the_targets_and_only_delay_lag_arrivals(self):
        with duckdb.connect(config={"threads": 1}) as con, TemporaryDirectory() as tmp:
            con.execute("""
                CREATE TEMP TABLE hourly_departures AS
                WITH hours AS (
                    SELECT hour_local FROM range(
                        TIMESTAMP '2025-08-29', TIMESTAMP '2025-09-01', INTERVAL '1 hour'
                    ) AS training(hour_local)
                    UNION ALL
                    SELECT hour_local FROM range(
                        TIMESTAMP '2025-10-01', TIMESTAMP '2025-10-05', INTERVAL '1 hour'
                    ) AS holdout(hour_local)
                )
                SELECT 'A' AS station_id, 'Station A' AS station_name, hour_local,
                       timezone('America/New_York', hour_local) AS hour_instant,
                       timezone('America/New_York', hour_local) + INTERVAL '1 hour'
                           AS count_available_at,
                       date_part('hour', hour_local)::BIGINT AS departures
                FROM hours
            """)
            run_sql(con, "baseline.sql", {"holdout_start": date(2025, 9, 1),
                                         "end_date": date(2025, 11, 1)})
            output = Path(tmp)
            run_latency(con, output, output)
            cases = con.execute("""
                SELECT delay_hours, count(*), sum(actual)
                FROM latency_predictions GROUP BY delay_hours ORDER BY delay_hours NULLS LAST
            """).fetchall()
            self.assertEqual(cases, [(case, 96, 1104) for case in (*DELAY_HOURS, None)])
            arrival = con.execute("""
                SELECT delay_hours, lags_available, recent_lag_available
                FROM latency_predictions WHERE hour_local = TIMESTAMP '2025-10-01 01:00:00'
                ORDER BY delay_hours NULLS LAST
            """).fetchall()
            self.assertEqual(arrival, [(0, 1, True)] +
                             [(case, 0, False) for case in (*DELAY_HOURS[1:], None)])
            self.assertTrue((output / "october_latency.parquet").is_file())


if __name__ == "__main__":
    unittest.main()
