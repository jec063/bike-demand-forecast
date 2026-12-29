"""Generate two small synthetic archives and one complete Gold month offline."""

import csv
import io
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from lake.bronze import atomic_json, digest, partition
from lake.build import gold, silver
from lake.quality import validate
from pipeline import CSV_COLUMNS


def demo(root):
    root.mkdir(parents=True, exist_ok=False)
    for month in ("2030-01", "2030-02"):
        folder = partition(root / "bronze", month)
        stem = month.replace("-", "") + "-citibike-tripdata"
        member = stem + "_1.csv"
        data = io.StringIO()
        writer = csv.writer(data)
        writer.writerow(CSV_COLUMNS)
        for i in range(12):
            start = f"{month}-01 08:{5 * i:02}:00"
            if month == "2030-02" and i == 0:
                start = "2030-01-31 23:59:00"
            writer.writerow(
                [
                    f"{int(month[-2:]) * 100 + i:016X}",
                    "classic_bike",
                    start,
                    month + "-01 09:01:00",
                    "North",
                    "01.10",
                    "South",
                    "02",
                    40,
                    -74,
                    41,
                    -73,
                    "member" if i % 2 else "casual",
                ]
            )
        folder.mkdir(parents=True)
        path = folder / (stem + ".zip")
        with ZipFile(path, "w") as archive:
            archive.writestr(
                ZipInfo(member), data.getvalue(), compress_type=ZIP_DEFLATED
            )
        sha = digest(path)
        version = folder / sha
        version.mkdir()
        meta = dict(
            month=month,
            url="synthetic",
            file=path.name,
            members=[member],
            parts=1,
            bytes=path.stat().st_size,
            sha256=sha,
        )
        path.rename(version / path.name)
        atomic_json(version / "manifest.json", meta)
        atomic_json(folder / "active.json", meta)
        silver(root, month)
    gold(root, "2030-01")
    return validate(root, ["2030-01", "2030-02"], ["2030-01"])
