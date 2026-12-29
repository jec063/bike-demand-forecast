"""Build the exact transfer allowlist from committed lake partitions."""

import json
import re

from lake.bronze import digest, partition
from lake.build import TABLES, connect, following

LAYERS = ("bronze", "silver", "gold")


def selected_files(root, layer, month):
    folder = partition(root / layer, month)
    if layer == "bronze":
        active = folder / "active.json"
        meta = json.loads(active.read_text())
        sha = meta["sha256"]
        if (
            not re.fullmatch("[0-9a-f]{64}", sha)
            or meta["file"] != month.replace("-", "") + "-citibike-tripdata.zip"
        ):
            raise ValueError("Unsafe archive reference")
        version = folder / sha
        record = version / "manifest.json"
        archive = version / meta["file"]
        if (
            meta != json.loads(record.read_text())
            or meta["month"] != month
            or archive.stat().st_size != meta["bytes"]
        ):
            raise ValueError("Archive mismatch")
        return {active: None, record: None, archive: sha}
    record = folder / "manifest.json"
    meta = json.loads(record.read_text())
    tables = TABLES if layer == "gold" else ("trips", "quarantine")
    if meta["month"] != month or set(meta["files"]) != {t + ".parquet" for t in tables}:
        raise ValueError("Incomplete partition")
    return {record: None, **{folder / k: v for k, v in meta["files"].items()}}


def catalog(root, layers, months):
    files = {}
    quality = {}
    with connect() as db:
        for layer in layers:
            if layer not in LAYERS:
                raise ValueError("Unknown layer")
            for month in months:
                selected = selected_files(root, layer, month)
                stats = {}
                for path, expected in selected.items():
                    if not path.resolve().is_relative_to(root.resolve()):
                        raise ValueError("Path outside lake")
                    sha = digest(path)
                    if expected and sha != expected:
                        raise ValueError("Source checksum mismatch")
                    key = path.relative_to(root).as_posix()
                    info = {"sha256": sha, "size": path.stat().st_size}
                    if path.suffix == ".parquet":
                        table = db.read_parquet(str(path), hive_partitioning=False)
                        info["schema"] = dict(zip(table.columns, map(str, table.types)))
                        stats[path.stem] = table.count("*").fetchone()[0]
                        if path.stem in ("hourly", "daily", "summary"):
                            totals = table.aggregate(
                                "sum(departures),sum(arrivals),sum(members)"
                            ).fetchone()
                            if stats.setdefault("flows", list(totals)) != list(totals):
                                raise ValueError("Gold flow mismatch")
                    files[key] = info
                if layer != "bronze":
                    folder = partition(root / layer, month)
                    meta = json.loads((folder / "manifest.json").read_text())
                    if layer == "silver":
                        if (
                            stats["trips"] != meta["accepted"]
                            or stats["trips"] + stats["quarantine"] != meta["rows"]
                        ):
                            raise ValueError("Silver totals mismatch")
                        active = partition(root / "bronze", month) / "active.json"
                        if (
                            active.exists()
                            and json.loads(active.read_text())["sha256"]
                            != meta["inputs"][0]
                        ):
                            raise ValueError("Stale Silver")
                    else:
                        if any(stats[k] != meta["rows"][k] for k in TABLES):
                            raise ValueError("Gold totals mismatch")
                        for i, source in enumerate((month, following(month))):
                            record = (
                                partition(root / "silver", source) / "manifest.json"
                            )
                            if (
                                record.exists()
                                and json.loads(record.read_text())["files"][
                                    "trips.parquet"
                                ]
                                != meta["inputs"][i]
                            ):
                                raise ValueError("Stale Gold")
                quality[f"{layer}/{month}"] = stats
    if not files:
        raise ValueError("Empty selection")
    return dict(
        version=1,
        layers=sorted(layers),
        months=sorted(months),
        files=files,
        quality=quality,
    )
