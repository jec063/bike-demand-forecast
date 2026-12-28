"""Repeat equivalent membership aggregates and fresh versus cached ingestion."""
import platform
import resource
import statistics
import sys
import tempfile
import time
from pathlib import Path

import duckdb

from lake.build import connect, following, partition, silver


def benchmark(root, month):
    results = {}
    with tempfile.TemporaryDirectory(dir=root) as tmp, connect() as db:
        path = partition(root / "silver", month) / "trips.parquet"
        csv = Path(tmp) / "trips.csv"
        data = db.read_parquet(str(path), hive_partitioning=False)
        data.write_csv(str(csv), header=True)
        data.create_view("one_month")
        db.read_csv(str(csv), columns=dict(zip(data.columns, map(str, data.types))),
                    header=True, auto_detect=False, delimiter=",").create_view("csv_month")
        db.read_parquet(str(root / "silver/*/*/trips.parquet"), hive_partitioning=True).create_view("all_trips")
        year, number = month.split("-")
        dates = f"ended_at >= '{month}-01' AND ended_at < '{following(month)}-01'"
        queries = {
            "CSV": "csv_month", "Parquet": "one_month",
            "All partitions": f"all_trips WHERE {dates}",
            "Hive filter": f"all_trips WHERE {dates} AND year={year} AND month='{number}'",
        }
        reference = None
        for name, source in queries.items():
            query = f"SELECT member_casual,count(*),sum(round(duration_seconds)) FROM {source} GROUP BY 1 ORDER BY 1"
            times = []
            for i in range(4):
                start = time.perf_counter()
                rows = db.execute(query).fetchall()
                times.append(time.perf_counter() - start)
                if reference is None:
                    reference = rows
                if rows != reference:
                    raise ValueError("Query mismatch")
            results[name] = times[1:]
        sizes = [csv.stat().st_size, path.stat().st_size]
    results["Fresh Bronze + Silver"] = []
    results["Cached Bronze + Silver"] = []
    for _ in range(3):
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            for name in ("Fresh Bronze + Silver", "Cached Bronze + Silver"):
                start = time.perf_counter()
                meta = silver(Path(tmp), month)
                results[name].append(time.perf_counter() - start)
                if meta["accepted"] != sum(row[1] for row in reference):
                    raise ValueError("Rerun count mismatch")
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    lines = ["# Lake benchmark", "", f"{month} · {meta['accepted']:,} accepted records · "
             f"CSV {sizes[0]:,} bytes · Zstd Parquet {sizes[1]:,} bytes.", "",
             f"{platform.system()} {platform.machine()}, Python {platform.python_version()}, "
             f"DuckDB {duckdb.__version__}, two threads, process peak RSS "
             f"{rss / (1024**2 if sys.platform == 'darwin' else 1024):.1f} MiB.", "",
             "| Operation | Seconds per trial | Median seconds |", "| --- | --- | ---: |"]
    for name, times in results.items():
        samples = ", ".join(f"{t:.5f}" for t in times)
        lines.append(f"| {name} | {samples} | {statistics.median(times):.5f} |")
    lines.extend(["", "Queries group by membership and count rides and sum rounded duration seconds. "
                  "All four results matched. The CSV uses the same typed columns as one Silver file. "
                  "The two lake scans filter end timestamps across all Silver files, then add explicit "
                  "Hive year and month predicates for the final scan. Parquet statistics can also skip "
                  "row groups during the first scan.", "",
                  "One warm-up per query, fixed order, OS cache retained. Each ingestion pair starts "
                  "in a disposable empty directory with a network download and ends with a verified "
                  "cache hit. Network and shared hardware vary. Peak memory covers the whole process.", ""])
    return "\n".join(lines)
