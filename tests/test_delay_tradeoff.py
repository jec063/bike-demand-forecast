import tempfile
import unittest
from datetime import date
from pathlib import Path

import duckdb
import numpy as np

from delay_tradeoff import block_estimates, break_even, daily_errors


class DelayTradeoffTests(unittest.TestCase):
    def test_break_even_and_dominance(self):
        self.assertEqual(break_even(1, -3), "25.0%")
        self.assertEqual(break_even(2, 1), "No crossing")
        self.assertEqual(break_even(0, 0), "All shares tie")

    def test_blocks_keep_scenarios_paired_and_weight_by_coverage(self):
        counts = np.arange(1, 32)
        totals = counts[:, None] * [2, -3]
        estimates = block_estimates(totals, counts)
        np.testing.assert_array_equal(estimates, np.tile([2, -3], (5000, 1)))

    def test_paired_error_direction_and_missing_scenario(self):
        with tempfile.TemporaryDirectory() as tmp, duckdb.connect() as con:
            path = Path(tmp) / "scores.parquet"
            con.execute("""
                CREATE TABLE scores AS SELECT 'A' AS station_id,
                    DATE '2025-10-01' + i::INTEGER AS hour_local,
                    d AS delay_hours, 10 AS actual, 12 AS frozen, 9 AS trained
                FROM range(31) days(i), unnest([0, 1, 2, 3, 6]) delays(d)
            """)
            con.table("scores").write_parquet(str(path))
            totals, counts = daily_errors(path, date(2025, 10, 1))
            np.testing.assert_array_equal(totals, -np.ones((31, 5)))
            np.testing.assert_array_equal(counts, np.ones(31))
            con.execute("DELETE FROM scores WHERE delay_hours = 1")
            con.table("scores").write_parquet(str(path))
            with self.assertRaisesRegex(ValueError, "paired"):
                daily_errors(path, date(2025, 10, 1))
