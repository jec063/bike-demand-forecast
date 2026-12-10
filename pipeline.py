"""Download the official NYC archives and evaluate hourly departure forecasts."""

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

import duckdb

ROOT = Path(__file__).resolve().parent
SOURCE_BUCKET = "https://s3.amazonaws.com/tripdata"
START_DATE = date(2025, 4, 1)
HOLDOUT_START = date(2025, 9, 1)
END_DATE = date(2025, 10, 1)
CSV_COLUMNS = (
    "ride_id", "rideable_type", "started_at", "ended_at", "start_station_name",
    "start_station_id", "end_station_name", "end_station_id", "start_lat",
    "start_lng", "end_lat", "end_lng", "member_casual",
)
CSV_TYPES = {
    column: "TIMESTAMP" if column in ("started_at", "ended_at") else "VARCHAR"
    for column in CSV_COLUMNS
}


def archive_manifest(end=END_DATE):
    sources = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    # Include the archive for the following month to capture late-ending rides.
    return [source for source in sources if date.fromisoformat(source["month"]) <= end]


def check_archive(path, source):
    if path.stat().st_size != source["bytes"]:
        raise ValueError(f"{path.name}: archive size differs from the verified source")
    with path.open("rb") as archive:
        digest = hashlib.file_digest(archive, "sha256").hexdigest()
    if digest != source["sha256"]:
        raise ValueError(f"{path.name}: SHA-256 differs from the verified source")


def download_archives(raw_dir, end=END_DATE):
    raw_dir.mkdir(parents=True, exist_ok=True)
    for source in archive_manifest(end):
        path = raw_dir / source["file"]
        if path.is_file():
            check_archive(path, source)
            print(f"Verified cached {path.name}", flush=True)
            continue
        print(f"Downloading {path.name}", flush=True)
        with tempfile.TemporaryDirectory(prefix=".download-", dir=raw_dir) as work_dir:
            partial = Path(work_dir) / path.name
            with urlopen(f"{SOURCE_BUCKET}/{path.name}", timeout=90) as response:
                with partial.open("wb") as output:
                    shutil.copyfileobj(response, output, length=1024 * 1024)
            check_archive(partial, source)
            partial.replace(path)


def run_sql(con, name, params=None):
    con.execute((ROOT / "sql" / name).read_text(encoding="utf-8"), params)


def initialize(con):
    con.execute("""
        CREATE TEMP TABLE archive_rides (
            ride_id VARCHAR, started_at TIMESTAMP, ended_at TIMESTAMP,
            station_id VARCHAR, station_name VARCHAR
        );
        CREATE TEMP TABLE retained_ride_ids (ride_id UBIGINT);
        CREATE TEMP TABLE system_bins (bin_local TIMESTAMP, departures BIGINT);
        CREATE TEMP TABLE departures_by_name (
            hour_local TIMESTAMP, station_id VARCHAR, station_name VARCHAR,
            departures BIGINT, latest_ended_at TIMESTAMP
        );
    """)


def ingest_archive(con, path, source, work_dir, end=END_DATE, excluded_start_date=None):
    month = date.fromisoformat(source["month"])
    con.execute("DELETE FROM archive_rides")
    files = []
    with ZipFile(path) as archive:
        members = sorted(archive.namelist())
        prefix = path.stem
        expected = sorted(f"{prefix}_{part}.csv" for part in range(1, source["parts"] + 1))
        if members != expected or not re.fullmatch(r"\d{6}-citibike-tripdata", prefix):
            raise ValueError(f"{path.name}: unexpected archive members {members}")

        for member in members:
            # A full read checks the member CRC. Only one unpacked CSV lives on disk.
            csv_path = work_dir / "rides.csv"
            with archive.open(member) as stream, csv_path.open("wb") as output:
                shutil.copyfileobj(stream, output, length=1024 * 1024)
            with csv_path.open(encoding="utf-8", newline="") as stream:
                if next(csv.reader(stream), []) != list(CSV_COLUMNS):
                    raise ValueError(f"{member}: unexpected CSV header")
            row_count = con.execute("""
                INSERT INTO archive_rides
                SELECT nullif(trim(ride_id), ''), started_at, ended_at,
                       nullif(trim(start_station_id), ''), nullif(trim(start_station_name), '')
                FROM read_csv(?, columns = ?, auto_detect = false, header = true,
                              delim = ',', quote = '"', escape = '"', strict_mode = true)
            """, [str(csv_path), CSV_TYPES]).fetchone()[0]
            csv_path.unlink()
            if row_count == 0:
                raise ValueError(f"{member}: archive member has no rows")
            files.append({"file": member, "rows": row_count})
    rows, invalid_ids, invalid_times, wrong_end_month, first, last = con.execute("""
        SELECT count(*),
               count(*) FILTER (WHERE ride_id IS NULL
                                 OR NOT regexp_full_match(ride_id, '[0-9A-F]{16}')),
               count(*) FILTER (WHERE started_at IS NULL OR ended_at IS NULL
                                 OR (started_at >= $start_date AND started_at < $end_date
                                     AND started_at::DATE IS DISTINCT FROM $excluded_start_date::DATE
                                     AND started_at > ended_at)),
               count(*) FILTER (WHERE ended_at < $month::DATE
                                 OR ended_at >= $month::DATE + INTERVAL '1 month'),
               min(started_at), max(started_at)
        FROM archive_rides
    """, {"month": month, "start_date": START_DATE, "end_date": end,
          "excluded_start_date": excluded_start_date}).fetchone()
    if invalid_ids or invalid_times or wrong_end_month or rows != sum(file["rows"] for file in files):
        raise ValueError(
            f"{path.name}: {rows} rows, {invalid_ids} invalid ride IDs, "
            f"{invalid_times} invalid start/end times, {wrong_end_month} out-of-month end times"
        )
    # A clock-change day can be omitted when archive wall times have no UTC offset.
    con.execute("""
        DELETE FROM archive_rides
        WHERE started_at < ? OR started_at >= ? OR started_at::DATE = ?::DATE
    """, [START_DATE, end, excluded_start_date])
    retained, spill_in, missing_station, longest_trip = con.execute("""
        SELECT count(*), count(*) FILTER (WHERE started_at < ?),
               count(*) FILTER (WHERE station_id IS NULL),
               max(epoch(ended_at - started_at)) / 3600
        FROM archive_rides
    """, [month]).fetchone()
    # A 16-digit hexadecimal ride ID fits exactly in an unsigned 64-bit integer.
    con.execute("""
        INSERT INTO retained_ride_ids
        SELECT CAST('0x' || ride_id AS UBIGINT) FROM archive_rides
    """)
    run_sql(con, "aggregate.sql")
    return {
        "month": source["month"], "archive": path.name, "sha256": source["sha256"],
        "files": files, "rows": rows, "retained_starts": retained,
        "retained_starts_from_prior_month": spill_in,
        "missing_start_station": missing_station, "longest_retained_trip_hours": longest_trip,
        "first_start_local": first.isoformat(), "last_start_local": last.isoformat(),
    }


def build_panel(con, start=START_DATE, holdout_start=HOLDOUT_START, end=END_DATE):
    run_sql(con, "hourly.sql", {"start_date": start, "end_date": end})
    run_sql(con, "stations.sql", {"start_date": start, "holdout_start": holdout_start})
    run_sql(con, "panel.sql")
    run_sql(con, "baseline.sql", {"holdout_start": holdout_start, "end_date": end})


def save_outputs(con, audit, build_dir):
    build_dir.mkdir(parents=True, exist_ok=True)
    for table in ("hourly_departures", "holdout_predictions"):
        con.table(table).order("hour_local, station_id").write_parquet(
            str(build_dir / f"{table}.parquet")
        )
    for month in audit:
        month_start = date.fromisoformat(month["month"])
        if month_start >= END_DATE:
            continue
        expected, covered, min_hour, missing_bins = con.execute("""
            SELECT count(*), count(*) FILTER (WHERE populated_bins = 12),
                   min(system_departures), sum(12 - populated_bins)
            FROM coverage
            WHERE date_trunc('month', hour_local) = ?
        """, [month_start]).fetchone()
        month.update(
            expected_hours=expected, covered_hours=covered,
            min_system_hour_departures=min_hour, empty_five_minute_bins=missing_bins,
        )
    missing_hours = con.execute("""
        SELECT hour_local, empty_bins_local
        FROM coverage WHERE populated_bins < 12 ORDER BY hour_local
    """).fetchall()
    coverage_audit = {
        "archives": audit,
        "excluded_hours": [
            {"hour_local": hour.isoformat(), "empty_bins_local": [part.isoformat() for part in bins]}
            for hour, bins in missing_hours
        ],
    }
    (build_dir / "coverage.json").write_text(
        json.dumps(coverage_audit, indent=2) + "\n", encoding="utf-8"
    )


def verify_ride_ids(con):
    rows, distinct_ids = con.execute("""
        SELECT count(*), count(DISTINCT ride_id) FROM retained_ride_ids
    """).fetchone()
    if rows != distinct_ids:
        raise ValueError(f"{rows - distinct_ids:,} duplicate ride IDs in the target window")


@contextmanager
def hourly_panel(raw_dir, end=END_DATE, excluded_start_date=None):
    scratch_dir = os.environ.get("TMPDIR") or raw_dir
    with tempfile.TemporaryDirectory(prefix="bike-pipeline-", dir=scratch_dir) as tmp:
        work_dir = Path(tmp)
        with duckdb.connect(config={"threads": 3, "memory_limit": "4GB"}) as con:
            con.execute("SET temp_directory = ?", [str(work_dir)])
            con.execute("SET TimeZone = 'UTC'")
            initialize(con)
            audit = []
            for source in archive_manifest(end):
                path = raw_dir / source["file"]
                print(f"Checking schema and aggregating {path.name}", flush=True)
                audit.append(ingest_archive(
                    con, path, source, work_dir, end=end, excluded_start_date=excluded_start_date
                ))
            verify_ride_ids(con)
            con.execute("DROP TABLE retained_ride_ids; DROP TABLE archive_rides")
            build_panel(con, end=end)
            con.execute("DROP TABLE departures_by_name; DROP TABLE system_bins")
            yield con, audit


def run_baseline(raw_dir, build_dir, report_dir):
    from report import write_report

    with hourly_panel(raw_dir) as (con, audit):
        save_outputs(con, audit, build_dir)
        write_report(con, audit, report_dir)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=("download", "baseline", "boosted", "intervals", "latency", "delay-training",
                   "december-holdout")
    )
    parser.add_argument("--raw-dir", type=Path, default=ROOT.parent / "bike-data")
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build")
    parser.add_argument("--report-dir", type=Path, default=ROOT / "reports")
    args = parser.parse_args()
    if args.command == "december-holdout":
        from december_holdout import DECEMBER_END, FALL_BACK_DATE, run_december_holdout

        download_archives(args.raw_dir, end=DECEMBER_END)
        with hourly_panel(args.raw_dir, end=DECEMBER_END,
                          excluded_start_date=FALL_BACK_DATE) as (con, audit):
            run_december_holdout(con, audit, args.build_dir, args.report_dir)
        return

    if args.command in ("intervals", "latency", "delay-training"):
        from intervals import OCTOBER_END

        download_archives(args.raw_dir, end=OCTOBER_END)
        with hourly_panel(args.raw_dir, end=OCTOBER_END) as (con, audit):
            if args.command == "intervals":
                from intervals import run_intervals

                run_intervals(con, audit, args.build_dir, args.report_dir)
            elif args.command == "latency":
                from latency import run_latency

                run_latency(con, args.build_dir, args.report_dir)
            else:
                from delay_training import run_delay_training

                run_delay_training(con, args.build_dir, args.report_dir)
        return

    download_archives(args.raw_dir)
    if args.command in ("baseline", "boosted"):
        run_baseline(args.raw_dir, args.build_dir, args.report_dir)
    if args.command == "boosted":
        from boosted import run_boosted

        run_boosted(args.build_dir, args.report_dir)


if __name__ == "__main__":
    main()
