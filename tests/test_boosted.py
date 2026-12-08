from datetime import date, datetime
import unittest

import duckdb
import numpy as np

from boosted import FEATURES, evaluation_rows, training_rows
from pipeline import run_sql


class ForecastFeaturesTest(unittest.TestCase):
    def setUp(self):
        self.con = duckdb.connect()
        self.addCleanup(self.con.close)
        self.con.execute("""
            CREATE TABLE hourly_departures AS
            SELECT station_id, hour_local::TIMESTAMP AS hour_local,
                   timezone('America/New_York', hour_local::TIMESTAMP) AS hour_instant,
                   timezone('America/New_York', available::TIMESTAMP) AS count_available_at,
                   departures
            FROM (VALUES
                ('A', '2025-08-25 09:00', '2025-08-25 10:15', 7),
                ('A', '2025-08-31 20:00', '2025-09-01 00:00', 5),
                ('A', '2025-08-31 23:00', '2025-09-01 00:15', 13),
                ('A', '2025-09-01 05:00', '2025-09-01 06:15', 8),
                ('B', '2025-09-01 06:00', '2025-09-01 07:15', 15),
                ('A', '2025-09-01 07:00', '2025-09-01 09:01', 9),
                ('A', '2025-09-01 08:00', '2025-09-01 09:00', 0),
                ('A', '2025-09-01 09:00', '2025-09-01 10:15', 42),
                ('A', '2025-09-01 10:00', '2025-09-01 11:15', 99)
            ) AS rides(station_id, hour_local, available, departures)
        """)
        run_sql(self.con, "features.sql")

    def test_lags_use_only_same_station_covered_counts_available_at_issuance(self):
        _, x, y = evaluation_rows(self.con, datetime(2025, 9, 1, 9), datetime(2025, 9, 1, 10))
        self.assertEqual(y.tolist(), [42])
        row = dict(zip(FEATURES, x[0]))
        self.assertEqual(row["lag_1h"], 0)
        self.assertTrue(np.isnan(row["lag_2h"]))
        self.assertTrue(np.isnan(row["lag_3h"]))
        self.assertEqual(row["lag_4h"], 8)
        self.assertEqual(row["lag_168h"], 7)
        self.assertEqual(row["is_holiday"], 1)
        self.assertEqual(row["prior_week_holiday"], 0)

    def test_training_labels_are_available_before_the_frozen_fit(self):
        _, _, y = training_rows(self.con, date(2025, 9, 1))
        self.assertEqual(y.tolist(), [7, 5])

    def test_tuning_uses_only_validation_labels_available_when_model_freezes(self):
        _, _, y = evaluation_rows(
            self.con, date(2025, 8, 31), date(2025, 9, 1), available_by=date(2025, 9, 1)
        )
        self.assertEqual(y.tolist(), [5])


if __name__ == "__main__":
    unittest.main()
