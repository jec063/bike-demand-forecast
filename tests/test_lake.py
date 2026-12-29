import csv
import hashlib
import io
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from zipfile import BadZipFile, ZipFile

from lake.__main__ import months_between
from lake.bronze import acquire, partition
from lake.build import connect, gold, silver
from lake.quality import validate
from lake.storage import Blob, Local, restore, snapshot
from pipeline import CSV_COLUMNS


def archive(month, rows, header=CSV_COLUMNS):
    data = io.BytesIO()
    text = io.StringIO()
    writer = csv.writer(text)
    writer.writerow(header)
    writer.writerows(rows)
    with ZipFile(data, "w") as z:
        z.writestr(month.replace("-", "") + "-citibike-tripdata_1.csv", text.getvalue())
    data.seek(0)
    data.headers = {}
    return data


def ride(number, **changes):
    record = dict(zip(CSV_COLUMNS, [f"{number:016X}", "classic_bike", "2030-01-01 01:00:00",
                  "2030-01-01 01:04:00", "First", "01.10", "Second", "02", 40, -74, 41, -73, "member"]))
    record.update(changes)
    return list(record.values())


class LakeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "lake"
        self.month = "2030-01"
        # Use the in-memory ZIP length as the S3 listing size for each download.
        listing = patch("lake.bronze.discover")
        self.discovery = listing.start()
        self.addCleanup(listing.stop)

    def load(self, rows, month="2030-01"):
        data = archive(month, rows)
        self.discovery.return_value = ("fixture", len(data.getvalue()))
        with patch("lake.bronze.urlopen", return_value=data):
            return silver(self.root, month)

    def test_quarantine_and_retained_missing_station(self):
        result = self.load([ride(1, start_station_id=None), ride(2), ride(2),
                            ride(3, ride_id=""), ride(4, end_lat=91), ride(5, start_station_id="!"),
                            ride(6, started_at=None), ride(7, member_casual="x"),
                            ride(8, started_at="2030-01-02"), ride(9, ended_at=None)])
        self.assertEqual(result["accepted"], 1)
        self.assertEqual(result["failures"], dict(duplicate=2, missing_id=1, coordinates=1,
                         station=1, timestamp=2, category=1, duration=1))
        self.assertEqual(result["missing"]["start_station_id"], 1)

    def test_retry_schema_corruption_and_replacement(self):
        bad = archive(self.month, [], ["ride_id"])
        self.discovery.return_value = ("fixture", len(bad.getvalue()))
        with patch("lake.bronze.urlopen", return_value=bad):
            with self.assertRaisesRegex(ValueError, "schema"):
                acquire(self.root, self.month)
        self.discovery.return_value = ("fixture", 6)
        with patch("lake.bronze.urlopen", return_value=io.BytesIO(b"broken")) as fetch:
            fetch.return_value.headers = {}
            with self.assertRaises(BadZipFile):
                acquire(self.root, self.month)
        self.discovery.return_value = ("fixture", len(archive(self.month, [ride(1)]).getvalue()))
        with patch("lake.bronze.time.sleep"), patch("lake.bronze.urlopen", side_effect=[
                OSError(), archive(self.month, [ride(1)])]):
            original = acquire(self.root, self.month)
        new = archive(self.month, [ride(2)])
        self.discovery.return_value = ("fixture", len(new.getvalue()))
        sha = hashlib.sha256(new.getvalue()).hexdigest()
        with patch("lake.bronze.urlopen", return_value=new):
            self.assertEqual(acquire(self.root, self.month, sha)["sha256"], sha)
        folder = partition(self.root / "bronze", self.month)
        self.assertTrue((folder / original["sha256"] / original["file"]).exists())

    def test_idempotence_and_recovery(self):
        self.assertEqual(list(months_between("2029-12", self.month)), ["2029-12", self.month])
        self.load([ride(1)])
        path = partition(self.root / "silver", self.month) / "trips.parquet"
        stamp = path.stat().st_mtime_ns
        with patch("lake.bronze.urlopen", side_effect=AssertionError):
            silver(self.root, self.month)
            self.assertEqual(stamp, path.stat().st_mtime_ns)
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                validate(self.root, [self.month], [])
            self.assertEqual(silver(self.root, self.month)["accepted"], 1)

    def test_month_boundary_and_coverage(self):
        self.load([ride(i, started_at=f"2030-01-01 01:{5*i:02}:00",
                        ended_at="2030-01-01 02:00:00") for i in range(12)])
        with self.assertRaises(FileNotFoundError):
            gold(self.root, self.month)
        self.load([ride(20, started_at="2030-01-31 23:55:00",
                        ended_at="2030-02-01 00:03:00")], "2030-02")
        result = gold(self.root, self.month)
        self.assertEqual(result["rows"]["targets"], 1)
        folder = partition(self.root / "gold", self.month)
        with connect() as db:
            rows = db.read_parquet(str(folder / "summary.parquet")).project(
                "station_id, departures, arrivals").order("station_id").fetchall()
            self.assertEqual(rows, [("01.10", 13, 0), ("02", 0, 12)])
        self.assertIn("Review", validate(self.root, [self.month, "2030-02"], [self.month]))

    def test_cross_month_duplicate(self):
        self.load([ride(1)])
        self.load([ride(1, started_at="2030-02-01", ended_at="2030-02-02")], "2030-02")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validate(self.root, [self.month, "2030-02"], [])

    def roundtrip(self, store):
        self.load([ride(1)])
        prefix = uuid.uuid4().hex
        snapshot(self.root, store, prefix)
        destination = self.root.parent / "copy"
        restore(destination, store, prefix)
        self.assertIn("1 accepted", validate(destination, [self.month], []))

    def test_local(self):
        self.roundtrip(Local(self.root.parent / "mirror"))

    @unittest.skipUnless(os.getenv("AZURITE_CONNECTION_STRING"), "Requires Azurite")
    def test_azurite(self):
        self.roundtrip(Blob())

    def test_panel_zero_and_available_lag(self):
        from lake.build import SQL

        with connect() as db:
            db.execute("""CREATE TABLE targets AS SELECT * FROM (VALUES
                ('A', timestamp '2025-10-01 08:00', 8, timestamp '2025-10-01 09:00'),
                ('A', timestamp '2025-10-01 09:00', 9, timestamp '2025-10-08 10:00'),
                ('B', timestamp '2025-10-08 08:00', 2, timestamp '2025-10-08 09:00'),
                ('B', timestamp '2025-10-08 09:00', 1, timestamp '2025-10-08 10:00')
            ) t(station_id,hour_local,departures,available_local)""")
            rows = db.execute((SQL / "panel.sql").read_text(), {"station": "A"}).fetchall()
            self.assertEqual([(r[2], r[4]) for r in rows], [(8, None), (9, None), (0, 8), (0, None)])
