"""Single-writer local builds. A manifest commits each partition last."""
import csv
import json
import shutil
import tempfile
from pathlib import Path
from zipfile import ZipFile

import duckdb

from lake.bronze import acquire, atomic_json, digest, partition
from pipeline import CSV_COLUMNS, ROOT

SQL = ROOT / "sql/lake"


def connect():
    return duckdb.connect(config={"threads": 2, "memory_limit": "2600MB"})


def manifest(folder):
    meta = json.loads((folder / "manifest.json").read_text())
    for name, sha in meta["files"].items():
        if digest(folder / name) != sha:
            raise ValueError(f"Damaged partition {folder}/{name}")
    return meta


def publish(stage, folder, stats):
    files = {p.name: digest(p) for p in stage.glob("*.parquet")}
    folder.mkdir(parents=True, exist_ok=True)
    for name in files:
        (stage / name).replace(folder / name)
    stats["files"] = files
    atomic_json(folder / "manifest.json", stats)
    return stats


def reusable(folder, inputs, force):
    if not force and (folder / "manifest.json").exists():
        try:
            prior = manifest(folder)
            if prior["inputs"] == inputs:
                return prior
        except (FileNotFoundError, ValueError):
            pass


def silver(root, month, force=False):
    source = acquire(root, month)
    archive = partition(root / "bronze", month) / source["sha256"] / source["file"]
    folder = partition(root / "silver", month)
    inputs = [source["sha256"], digest(SQL / "clean.sql")]
    prior = reusable(folder, inputs, force)
    if prior:
        return prior
    counts = []
    extras = {}
    with tempfile.TemporaryDirectory(dir=root) as tmp, connect() as db, ZipFile(archive) as z:
        stage = Path(tmp)
        for part, member in enumerate(source["members"], 1):
            path = stage / "part.csv"
            with z.open(member) as stream, path.open("wb") as out:
                shutil.copyfileobj(stream, out, 1024**2)
            with path.open(encoding="utf-8-sig") as stream:
                header = next(csv.reader(stream))
            extras[member] = sorted(set(header) - set(CSV_COLUMNS))
            db.read_csv(str(path), header=True, all_varchar=True, parallel=False,
                        delimiter=",", strict_mode=True).create_view("records", replace=True)
            db.execute(f"""CREATE OR REPLACE TEMP VIEW raw_part AS
                SELECT *, {part} AS source_part, row_number() OVER () AS source_row FROM records""")
            clean = db.sql((SQL / "clean.sql").read_text(), params={"period": month})
            clean.write_parquet(str(stage / f"{part}.pq"), compression="zstd")
            counts.append(db.read_parquet(str(stage / f"{part}.pq")).count("*").fetchone()[0])
            if not counts[-1]:
                raise ValueError("Empty CSV")
            path.unlink()
        db.read_parquet(str(stage / "*.pq")).create_view("clean")
        db.execute("""CREATE TEMP TABLE duplicates AS
            SELECT ride_id FROM clean WHERE ride_id IS NOT NULL GROUP BY 1 HAVING count(*) > 1""")
        db.execute("""CREATE VIEW classified AS SELECT c.* EXCLUDE(failure),
            CASE WHEN d.ride_id IS NOT NULL THEN 'duplicate' ELSE failure END AS reason
            FROM clean c LEFT JOIN duplicates d USING(ride_id)""")
        failures = dict(db.execute("SELECT reason,count(*) FROM classified GROUP BY 1").fetchall())
        accepted = failures.pop(None, 0)
        columns = ", ".join(f"count(*) - count({col})" for col in CSV_COLUMNS)
        missing = dict(zip(CSV_COLUMNS, db.execute(f"SELECT {columns} FROM clean").fetchone()))
        for name, query in [
            ("trips", "SELECT * EXCLUDE(reason) FROM classified WHERE reason IS NULL"),
            ("quarantine", "SELECT * FROM classified WHERE reason IS NOT NULL"),
        ]:
            db.sql(query).write_parquet(str(stage / f"{name}.parquet"), compression="zstd")
        if not accepted or accepted + sum(failures.values()) != sum(counts):
            raise ValueError("Source reconciliation failed")
        return publish(stage, folder, dict(inputs=inputs, month=month, rows=sum(counts),
                       parts=counts, accepted=accepted, failures=failures, missing=missing, extras=extras))


def following(month):
    year, number = map(int, month.split("-"))
    return f"{year + (number == 12)}-{number % 12 + 1:02d}"


TABLES = ("hourly", "daily", "summary", "targets")


def verified_silver(root, month):
    folder = partition(root / "silver", month)
    meta = manifest(folder)
    source = json.loads((partition(root / "bronze", month) / "active.json").read_text())
    if meta["inputs"] != [source["sha256"], digest(SQL / "clean.sql")]:
        raise ValueError("Stale Silver input")
    return meta


def gold(root, month, force=False):
    from datetime import date

    months = [month, following(month)]
    inputs = [verified_silver(root, m)["files"]["trips.parquet"] for m in months]
    inputs.extend(digest(SQL / f"{table}.sql") for table in TABLES)
    folder = partition(root / "gold", month)
    prior = reusable(folder, inputs, force)
    if prior:
        return prior
    bounds = dict(first=date.fromisoformat(month + "-01"),
                  stop=date.fromisoformat(months[1] + "-01"))
    with tempfile.TemporaryDirectory(dir=root) as tmp, connect() as db:
        paths = [str(partition(root / "silver", m) / "trips.parquet") for m in months]
        db.read_parquet(paths, hive_partitioning=False).create_view("trips")
        sizes = {}
        for table in TABLES:
            query = (SQL / f"{table}.sql").read_text()
            result = db.sql(query, params=bounds if "$first" in query else None)
            path = Path(tmp) / f"{table}.parquet"
            result.write_parquet(str(path), compression="zstd")
            db.read_parquet(str(path)).create_view(table)
            sizes[table] = db.table(table).count("*").fetchone()[0]
        totals = db.execute("""SELECT
            count(start_station_id) FILTER (WHERE started_at >= $first AND started_at < $stop),
            count(end_station_id) FILTER (WHERE ended_at >= $first AND ended_at < $stop)
            FROM trips""", bounds).fetchone()
        for table in ("hourly", "daily", "summary"):
            if db.execute(f"SELECT sum(departures),sum(arrivals) FROM {table}").fetchone() != totals:
                raise ValueError("Flow totals disagree")
        return publish(Path(tmp), folder, dict(inputs=inputs, month=month, rows=sizes))
