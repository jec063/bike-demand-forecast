import csv
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import duckdb
import numpy as np

from december_holdout import DECEMBER_END, FALL_BACK_DATE
from intervals import OCTOBER_END, bounds, conformal_quantile, demand_scale
from pipeline import CSV_COLUMNS, archive_manifest, ingest_archive, initialize


class IntervalTest(unittest.TestCase):
    def test_quantile_uses_finite_sample_rank_without_interpolation(self):
        scores = np.array([7, 2, 4, 6, 9, 1, 8, 3, 5])
        self.assertEqual(conformal_quantile(scores, 0.80), 8)
        self.assertEqual(conformal_quantile(scores, 0.90), 9)
        with self.assertRaises(ValueError):
            conformal_quantile(scores[:3], 0.90)

    def test_demand_scaled_bounds_are_nonnegative_and_expand_with_demand(self):
        predictions = np.array([0.0, 1.0, 16.0])
        lower, upper = bounds(predictions, 2 * demand_scale(predictions))
        np.testing.assert_array_equal(lower, [0, 0, 8])
        np.testing.assert_array_equal(upper, [2, 3, 24])

    def test_archive_manifest_includes_the_following_month(self):
        self.assertEqual(archive_manifest()[-1]["month"], "2025-10-01")
        self.assertEqual(archive_manifest(OCTOBER_END)[-1]["month"], "2025-11-01")
        self.assertEqual(archive_manifest(DECEMBER_END)[-1]["month"], "2026-01-01")

    def test_november_archive_keeps_october_starts_and_ignores_november_fall_back(self):
        data = io.StringIO()
        writer = csv.DictWriter(data, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerow({
            "ride_id": "0000000000000001",
            "started_at": "2025-10-31 23:53:00",
            "ended_at": "2025-11-01 00:04:00",
            "start_station_id": "A",
        })
        writer.writerow({
            "ride_id": "0000000000000002",
            "started_at": "2025-11-02 01:55:00",
            "ended_at": "2025-11-02 01:05:00",
            "start_station_id": "B",
        })
        source = {"month": "2025-11-01", "parts": 1, "sha256": "synthetic"}
        with TemporaryDirectory() as tmp, duckdb.connect() as con:
            scratch = Path(tmp)
            archive = scratch / "202511-citibike-tripdata.zip"
            with ZipFile(archive, "w") as zipped:
                zipped.writestr("202511-citibike-tripdata_1.csv", data.getvalue())
            initialize(con)
            audit = ingest_archive(con, archive, source, scratch, end=OCTOBER_END)
            self.assertEqual(audit["retained_starts"], 1)
            self.assertEqual(con.execute("""
                SELECT station_id, departures FROM departures_by_name
            """).fetchall(), [("A", 1)])


    def test_extended_panel_skips_fall_back_with_an_explicit_date(self):
        data = io.StringIO()
        writer = csv.DictWriter(data, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerow({
            "ride_id": "0000000000000001",
            "started_at": "2025-11-02 01:55:00",
            "ended_at": "2025-11-02 01:05:00",
            "start_station_id": "A",
        })
        writer.writerow({
            "ride_id": "0000000000000002",
            "started_at": "2025-11-03 01:00:00",
            "ended_at": "2025-11-03 01:30:00",
            "start_station_id": "B",
        })
        source = {"month": "2025-11-01", "parts": 1, "sha256": "synthetic"}
        with TemporaryDirectory() as tmp, duckdb.connect() as con:
            scratch = Path(tmp)
            archive = scratch / "202511-citibike-tripdata.zip"
            with ZipFile(archive, "w") as zipped:
                zipped.writestr("202511-citibike-tripdata_1.csv", data.getvalue())
            initialize(con)
            with self.assertRaisesRegex(ValueError, "1 invalid start/end times"):
                ingest_archive(con, archive, source, scratch, end=DECEMBER_END)
            audit = ingest_archive(
                con, archive, source, scratch, end=DECEMBER_END,
                excluded_start_date=FALL_BACK_DATE,
            )
            self.assertEqual(audit["retained_starts"], 1)
            self.assertEqual(con.execute("SELECT station_id FROM departures_by_name").fetchall(), [("B",)])


if __name__ == "__main__":
    unittest.main()
