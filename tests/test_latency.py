from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import duckdb
import numpy as np

from boosted import CALENDAR_FEATURES, FEATURES, fit_model
from delay_training import run_delay_training
from latency import DELAY_HOURS, run_latency
from pipeline import run_sql


class LatencyReplayTest(unittest.TestCase):
    def setUp(self):
        self.con = duckdb.connect(config={"threads": 1})
        self.addCleanup(self.con.close)
        self.con.execute("""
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
        run_sql(self.con, "baseline.sql", {"holdout_start": date(2025, 9, 1),
                                          "end_date": date(2025, 11, 1)})

    def test_all_scenarios_keep_the_targets_and_only_delay_lag_arrivals(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            run_latency(self.con, output, output)
            cases = self.con.execute("""
                SELECT delay_hours, count(*), sum(actual)
                FROM latency_predictions GROUP BY delay_hours ORDER BY delay_hours NULLS LAST
            """).fetchall()
            self.assertEqual(cases, [(case, 96, 1104) for case in (*DELAY_HOURS, None)])
            arrival = self.con.execute("""
                SELECT delay_hours, lags_available, recent_lag_available
                FROM latency_predictions WHERE hour_local = TIMESTAMP '2025-10-01 01:00:00'
                ORDER BY delay_hours NULLS LAST
            """).fetchall()
            self.assertEqual(arrival, [(0, 1, True)] +
                             [(case, 0, False) for case in (*DELAY_HOURS[1:], None)])
            self.assertTrue((output / "october_latency.parquet").is_file())

    def test_delay_training_repeats_only_available_training_labels(self):
        self.con.execute("""
            UPDATE hourly_departures
            SET count_available_at = count_available_at + INTERVAL '1 minute'
            WHERE hour_local = TIMESTAMP '2025-08-31 23:00:00'
        """)
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            run_latency(self.con, output, output)
            with patch("delay_training.fit_model", wraps=fit_model) as fit:
                run_delay_training(self.con, output, output)
            frozen_features, frozen_labels = fit.call_args_list[0].args[:2]
            calendar_features = fit.call_args_list[1].args[0]
            trained_features, trained_labels = fit.call_args_list[2].args[:2]
            expected = np.tile(np.arange(24), 3)[:-1]
            np.testing.assert_array_equal(frozen_labels, expected)
            np.testing.assert_array_equal(trained_labels, np.tile(expected, len(DELAY_HOURS)))
            np.testing.assert_array_equal(calendar_features, frozen_features[:, :len(CALENDAR_FEATURES)])
            lag_column = FEATURES.index("lag_1h")
            self.assertEqual(trained_features[1, lag_column], 0)
            self.assertTrue(np.isnan(trained_features[len(expected) + 1, lag_column]))

            matches = self.con.execute("""
                SELECT count(*),
                       count(*) FILTER (WHERE d.frozen = f.forecast
                                          AND d.calendar = c.forecast AND d.actual = f.actual)
                FROM delay_training_predictions AS d
                JOIN latency_predictions AS f USING (station_id, hour_local, delay_hours)
                JOIN latency_predictions AS c USING (station_id, hour_local)
                WHERE c.delay_hours IS NULL
            """).fetchone()
            self.assertEqual(matches, (96 * len(DELAY_HOURS), 96 * len(DELAY_HOURS)))
            self.assertTrue((output / "october_delay_training.parquet").is_file())
