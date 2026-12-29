"""Exercise dbt against an isolated seven-partition miniature lake."""
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import duckdb


def write_month(root, month, rows):
    folder = root / f"silver/year={month[:4]}/month={month[5:]}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "trips.parquet"
    with duckdb.connect() as db:
        db.execute("create table fixture(id int, started_at timestamp, ended_at timestamp, station varchar)")
        db.executemany("insert into fixture values (?,?,?,?)", rows)
        db.sql("""select printf('%016X', id) as ride_id, started_at, ended_at,
            station as start_station_id,'A' as end_station_id,'West' as start_station_name,
            'East' as end_station_name,40.0 as start_lat,40.1 as end_lat,-74.0 as start_lng,
            -74.1 as end_lng,'member' as member_casual,'classic_bike' as rideable_type,
            epoch(ended_at-started_at) as duration_seconds,1 as source_part,id as source_row
            from fixture""").write_parquet(str(path))
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    (folder / "manifest.json").write_text(json.dumps(dict(
        month=month, accepted=len(rows), rows=len(rows), files={"trips.parquet": sha})))


def fingerprint(database):
    with duckdb.connect(str(database), read_only=True) as db:
        return db.sql("""select count(*),count(distinct (station_id,hour_local)),
            sum(departures),sum(arrivals),sum(members),
            bit_xor(hash(station_id,hour_local,departures,arrivals,members,available_local))
            from fct_station_hourly""").fetchone()


def exercise(root):
    database = root / "test.duckdb"
    env = dict(os.environ, LAKE_ROOT=str(root), BIKE_TEST_DB=str(database))

    def run(*args, fail=False):
        result = subprocess.run(["dbt", *args, "--target", "test"], env=env)
        if result.returncode != int(fail):
            raise RuntimeError(args)
        if fail:
            results = json.loads(Path("target/run_results.json").read_text())["results"]
            detected = [row["unique_id"] for row in results if row["status"] == "fail"]
            if len(detected) != 2:
                raise AssertionError(detected)
            print("Detected", detected)

    months = ["2025-09", "2025-10", "2025-11", "2025-12", "2026-01", "2026-02", "2026-03"]
    for i, month in enumerate(months):
        write_month(root, month, [(i, month+"-01 00:01", month+"-01 01:00", "A")])
    run("compile")
    run("build", "--full-refresh")
    initial = fingerprint(database)
    run("run", "-s", "fct_station_hourly")
    assert initial == fingerprint(database)
    # Delete the original October ride, backfill a September start and add a null start.
    replacement = [(20, "2025-09-30 23:55", "2025-10-01 00:05", "B"),
                   (21, "2025-10-04 12:00", "2025-10-04 12:05", None)]
    write_month(root, "2025-10", replacement)
    run("build")
    updated = fingerprint(database)
    assert initial != updated and updated[0] == updated[1]
    run("build", "--full-refresh")
    assert updated == fingerprint(database)
    run("test")
    run("docs", "generate", "--static")
    print("Initial and corrected fingerprints", initial, updated, flush=True)
    write_month(root, "2025-10", replacement + [replacement[0]])
    with duckdb.connect(str(database)) as db:
        db.execute("update fct_station_hourly set arrivals=-1")
    run("test", "-s", "duplicate_rides", "valid_hours", fail=True)


if __name__ == "__main__":
    os.chdir(Path(__file__).parent)
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp))
