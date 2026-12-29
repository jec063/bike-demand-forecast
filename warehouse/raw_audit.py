"""Check formatting candidates against literal endpoint fields in the original CSVs."""
import csv
import io
import json
import os
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

import duckdb

root = Path(os.environ.get("LAKE_ROOT", Path(__file__).resolve().parents[2] / "lake"))
db = duckdb.connect(config={"threads": 2})
db.read_parquet(str(root / "silver/*/*/trips.parquet")).create_view("trips")
pairs = db.sql("""
    WITH ids AS (SELECT start_station_id AS id FROM trips UNION SELECT end_station_id FROM trips)
    SELECT a.id,b.id FROM ids a JOIN ids b ON rtrim(a.id,'0')=b.id
    WHERE regexp_full_match(a.id,'[0-9]+[.][0-9]+0') AND a.id<>b.id
""").fetchall()
ids = {key for pair in pairs for key in pair}
counts = Counter()
for active in sorted(root.glob("bronze/year=*/month=*/active.json")):
    meta = json.loads(active.read_text())
    with ZipFile(active.parent / meta["sha256"] / meta["file"]) as archive:
        for member in meta["members"]:
            with archive.open(member) as stream:
                rows = csv.reader(io.TextIOWrapper(stream, encoding="utf-8-sig", newline=""))
                header = next(rows)
                start = header.index("start_station_id")
                end = header.index("end_station_id")
                for row in rows:
                    for index in (start, end):
                        if row[index] in ids:
                            counts[row[index]] += 1
    print(meta["month"], len(counts), flush=True)
with Path(__file__).with_name("raw_evidence.csv").open("w", newline="") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["station_id", "raw_endpoint_count"])
    writer.writerows(sorted(counts.items()))
