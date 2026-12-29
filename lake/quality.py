"""Verify lineage, partition integrity, unique keys and reconciled counts."""
import json
from collections import Counter

from lake.bronze import check_archive, digest, partition
from lake.build import SQL, TABLES, connect, following, manifest, verified_silver


def validate(root, months, gold_months):
    missing = Counter()
    failures = Counter()
    total = accepted = 0
    previous = None
    lines = ["# Citi Bike lake quality", "",
             "| End month | Source | Accepted | Quarantined | Duplicate rows | Accepted % | Failures | Volume flag |",
             "| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |"]
    paths = []
    with connect() as db:
        for month in months:
            folder = partition(root / "bronze", month)
            source = json.loads((folder / "active.json").read_text())
            version = folder / source["sha256"]
            check_archive(version / source["file"], source)
            meta = verified_silver(root, month)
            folder = partition(root / "silver", month)
            path = str(folder / "trips.parquet")
            paths.append(path)
            rows = meta["rows"]
            count = db.read_parquet(path).count("*").fetchone()[0]
            reasons = dict(db.read_parquet(str(folder / "quarantine.parquet")).aggregate(
                "reason,count(*)").fetchall())
            if (reasons != meta["failures"] or count != meta["accepted"]
                    or rows != count + sum(reasons.values()) or rows != sum(meta["parts"])
                    or len(meta["parts"]) != source["parts"] or source["month"] != month
                    or source != json.loads((version / "manifest.json").read_text())):
                raise ValueError(f"Reconciliation failed for {month}")
            flag = "Review" if previous and abs(rows / previous - 1) > 0.5 else ""
            previous = rows
            total += rows
            accepted += count
            missing.update(meta["missing"])
            failures.update(reasons)
            detail = ", ".join(f"{k} {v}" for k, v in sorted(reasons.items()))
            lines.append(f"| {month} | {rows:,} | {count:,} | {rows-count:,} | "
                         f"{reasons.get('duplicate',0)} | {count/rows:.4%} | {detail} | {flag} |")
        db.read_parquet(paths, hive_partitioning=False).create_view("rides")
        if db.execute("""SELECT count(*) - count(DISTINCT ('0x'||ride_id)::UBIGINT)
                         FROM rides""").fetchone()[0]:
            raise ValueError("Duplicate ride across partitions")
        stations = db.execute("""SELECT count(*) FROM (
            SELECT start_station_id FROM rides WHERE start_station_id IS NOT NULL
            UNION SELECT end_station_id FROM rides WHERE end_station_id IS NOT NULL)""").fetchone()[0]
        for month in gold_months:
            folder = partition(root / "gold", month)
            meta = manifest(folder)
            expected = [verified_silver(root, m)["files"]["trips.parquet"]
                        for m in (month, following(month))]
            if meta["inputs"] != expected + [digest(SQL / f"{name}.sql") for name in TABLES]:
                raise ValueError("Stale Gold partition")
            for name, key in zip(TABLES, ("hour_local", "day", None, "hour_local")):
                db.read_parquet(str(folder / f"{name}.parquet")).create_view(name, replace=True)
                cols = "station_id," + key if key else "station_id"
                size, unique = db.execute(f"SELECT count(*),count(DISTINCT ({cols})) FROM {name}").fetchone()
                if size != unique or size != meta["rows"][name]:
                    raise ValueError("Invalid Gold key or count")
            if db.execute("""SELECT count(*) FROM hourly ANTI JOIN summary USING(station_id)""").fetchone()[0]:
                raise ValueError("Unknown station")
    lines.extend(["", f"{total:,} source rows = {accepted:,} accepted + {total-accepted:,} quarantined. "
                  f"{stations:,} distinct accepted station IDs across both endpoints. "
                  f"{len(gold_months)} Gold months checked. Volume flags indicate a change above 50% "
                  "from the preceding archive.", "", "| Field | Missing before quarantine | Complete |",
                  "| --- | ---: | ---: |"])
    for name, count in missing.items():
        lines.append(f"| {name} | {count:,} | {1-count/total:.4%} |")
    return "\n".join(lines) + "\n"
