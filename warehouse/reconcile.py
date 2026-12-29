"""Match dbt outputs to independently built 7A partitions and time equal queries."""
import os
import statistics
import time
from pathlib import Path

import duckdb

os.chdir(Path(__file__).parent)
root = Path(os.getenv("LAKE_ROOT", "../../lake"))
db = duckdb.connect(os.getenv("BIKE_DB", "bike.duckdb"), read_only=True,
                    config={"threads": 2, "memory_limit": "2400MB"})
for grain, key, fields in [
    ("hourly", "hour_local", ["departures", "arrivals", "members", "available_local"]),
    ("daily", "day", ["departures", "arrivals", "members", "net_out"]),
]:
    files = [str(root / "gold" / f"year={year}/month={month:02}/{grain}.parquet")
             for year, months in [(2025, range(9, 13)), (2026, range(1, 3))] for month in months]
    db.execute("create or replace temp view reference_data as " + db.read_parquet(files).sql_query())
    diff = " or ".join(f"a.{col} is distinct from b.{col}" for col in fields)
    count, errors = db.execute(f"""
        select count(*),count(*) filter(where {diff})
        from fct_station_{grain} a full join reference_data b using(station_id,{key})
    """).fetchone()
    print(grain, count, errors)
    if errors:
        raise ValueError("7A mismatch")
print(db.sql("select sum(source_rows),sum(scanned),sum(source_rows-scanned) from mart_data_quality").fetchone())
print(db.sql("select count(*) from dim_station").fetchone())
print(db.sql("""select isodow(hour_local)>5,sum(members)/sum(departures)
                from fct_station_hourly group by 1""").fetchall())
paths = [str(p) for p in root.glob("silver/*/*/trips.parquet")]
db.execute("create temp view files as " + db.read_parquet(paths).sql_query())
queries = {
    "Parquet": "select count(start_station_id) from files where started_at>='2025-09-01' and started_at<'2026-03-01'",
    "view": "select count(start_station_id) from fct_trips where started_at>='2025-09-01' and started_at<'2026-03-01'",
    "incremental": "select sum(departures) from fct_station_hourly",
    "table": "select sum(departures) from mart_monthly_demand",
}
for label, sql in queries.items():
    times = []
    for _ in range(4):
        start = time.perf_counter()
        value = db.execute(sql).fetchone()[0]
        times.append(time.perf_counter() - start)
        if value != 18552189:
            raise ValueError("Unexpected six-month departure count")
    print(label, [round(t * 1000, 3) for t in times[1:]], "median ms", statistics.median(times[1:])*1000)
pairs = db.sql(Path("sensitivity.sql").read_text())
pairs.write_csv("../reports/station_candidates.csv", header=True)
print("Candidate pairs", pairs.count("*").fetchone()[0])
