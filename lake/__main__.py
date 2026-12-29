"""Run monthly Citi Bike lake operations."""
import argparse
import os
import re
from pathlib import Path

from lake.bronze import acquire, discover, partition
from lake.build import SQL, connect, following, gold, silver
from lake.quality import validate
from lake.storage import Blob, Gen2, Local, restore, snapshot
from pipeline import ROOT


def months_between(first, last):
    for value in (first, last):
        partition(Path("."), value)
    if first > last:
        raise ValueError("Reversed month range")
    while first <= last:
        yield first
        first = following(first)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=os.getenv("LAKE_ROOT", ROOT.parent / "lake"))
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("discover", "ingest", "silver", "gold", "run", "validate", "quality", "query", "benchmark"):
        sub = commands.add_parser(command)
        sub.add_argument("first")
        if command != "benchmark":
            sub.add_argument("last", nargs="?")
        if command == "ingest":
            sub.add_argument("--replace-sha256")
        if command in ("silver", "gold", "run"):
            sub.add_argument("--rebuild", action="store_true")
        if command == "query":
            sub.add_argument("--sql", choices=["investigate", "profile"], default="investigate")
    panel = commands.add_parser("panel")
    panel.add_argument("first")
    panel.add_argument("last")
    panel.add_argument("station")
    panel.add_argument("output", type=Path)
    for command in ("snapshot", "restore"):
        sub = commands.add_parser(command)
        sub.add_argument("backend", choices=["local", "blob", "gen2"])
        sub.add_argument("prefix")
    args = parser.parse_args()
    root = args.root
    cmd = args.command
    if cmd in ("snapshot", "restore"):
        if not re.fullmatch("[A-Za-z0-9_-]+", args.prefix):
            parser.error("Use a single snapshot name")
        store = {"local": lambda: Local(os.environ["LAKE_MIRROR"]), "blob": Blob, "gen2": Gen2}
        operation = snapshot if cmd == "snapshot" else restore
        operation(root, store[args.backend](), args.prefix)
        return
    months = list(months_between(args.first, getattr(args, "last", None) or args.first))
    sources = months + [following(months[-1])]
    if cmd == "discover":
        for month in months:
            print(*discover(month))
    if cmd == "ingest":
        if args.replace_sha256 and len(months) != 1:
            parser.error("Replace a single month at a time")
        for month in months:
            print(acquire(root, month, args.replace_sha256))
    if cmd in ("silver", "run"):
        for month in sources if cmd == "run" else months:
            print(month, silver(root, month, args.rebuild)["accepted"], flush=True)
    if cmd in ("gold", "run"):
        for month in months:
            print(month, gold(root, month, args.rebuild)["rows"], flush=True)
    if cmd in ("run", "quality", "validate", "query", "panel"):
        report = validate(root, sources, months)
        if cmd == "quality":
            (ROOT / "reports/lake_quality.md").write_text(report)
        elif cmd == "panel":
            with connect() as db:
                paths = [str(partition(root / "gold", m) / "targets.parquet") for m in months]
                db.read_parquet(paths).create_view("targets")
                sql = (SQL / "panel.sql").read_text()
                db.sql(sql, params={"station": args.station}).write_parquet(
                    str(args.output), compression="zstd")
        elif cmd == "query":
            with connect() as db:
                paths = [str(partition(root / "gold", m) / "hourly.parquet") for m in months]
                db.read_parquet(paths).create_view("activity")
                db.sql((SQL / f"{args.sql}.sql").read_text()).show(max_rows=50)
        else:
            print(report)
    if cmd == "benchmark":
        from lake.benchmark import benchmark

        (ROOT / "reports/lake_benchmark.md").write_text(benchmark(root, args.first))


if __name__ == "__main__":
    main()
