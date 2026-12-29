"""Offline demo and opt-in snapshot commands. No account or resource creation."""

import argparse
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from lake.__main__ import months_between
from lake.bronze import acquire, atomic_json, partition
from lake.catalog import LAYERS
from lake.demo import demo
from lake.storage import Blob, Gen2, Local, settings
from lake.sync import recover, sync


def audit(operation, backend):
    return dict(
        run_id=uuid.uuid4().hex,
        started=datetime.now(timezone.utc).isoformat(),
        operation=operation,
        source="local lake",
        destination=backend,
        examined=0,
        uploaded=0,
        skipped=0,
        bytes_sent=0,
        bytes_received=0,
        retries=0,
        failed_transfers=0,
        validation="incomplete",
    )


def count_retry(log):
    log["retries"] += 1


def execute(args, log):
    if args.command == "demo":
        log.update(source="synthetic", destination="local lake")
        log["quality_report"] = demo(args.root)
        log["examined"] = 2
        log["validation"] = "lake validation passed"
        return
    if args.command == "ingest":
        log.update(source="Citi Bike NYC", destination="local Bronze", archives=[])
        for month in months_between(args.first, args.last or args.first):
            folder = partition(args.root / "bronze", month)
            cached = (folder / "active.json").exists()
            log["examined"] += 1
            item = acquire(args.root, month, on_retry=lambda: count_retry(log))
            log["archives"].append(
                {key: item[key] for key in ("file", "bytes", "sha256")}
            )
            if cached:
                log["skipped"] += 1
            else:
                log["bytes_received"] += item["bytes"]
        log["validation"] = "archive checksums passed"
        return
    backend = args.backend
    if backend != "local":
        _, _, emulator = settings("blob" if backend == "azurite" else backend)
        if not emulator and os.getenv("LAKE_IDENTITY", "default") not in (
            "default",
            "managed",
            "cli",
        ):
            raise ValueError("Invalid identity mode")
        if bool(emulator) != (backend == "azurite"):
            raise ValueError(
                "Select azurite explicitly or unset emulator configuration"
            )
    if args.command == "config":
        log["validation"] = "configuration only"
        return
    store = {
        "local": lambda: Local(args.mirror),
        "blob": Blob,
        "gen2": Gen2,
        "azurite": Blob,
    }[backend]()
    if args.command in ("inspect", "auth"):
        inventory = store.inventory("snapshots")
        log.update(examined=len(inventory), validation="snapshot list succeeded")
        if args.command == "inspect":
            log["snapshots"] = sorted(inventory)
            print(*sorted(inventory), sep="\n")
    elif args.command == "sync":
        if not args.dry_run and backend in ("blob", "gen2") and not args.allow_write:
            raise PermissionError("Explicit write opt-in required")
        months = list(months_between(args.first, args.last or args.first))
        sync(
            args.root,
            store,
            args.name,
            args.layers,
            months,
            log,
            args.dry_run,
            args.base,
        )
    else:
        log.update(
            source=backend,
            destination="local restore"
            if args.command == "restore"
            else "verification",
        )
        recover(
            store,
            args.name,
            log,
            destination=getattr(args, "destination", None),
            source=args.root if args.command == "verify" else None,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--backend", choices=["local", "azurite", "blob", "gen2"], default="local"
    )
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--mirror", type=Path, default=Path("build/mirror"))
    parser.add_argument("--report", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    for cmd in ("demo", "config", "auth", "inspect"):
        commands.add_parser(cmd)
    ingest = commands.add_parser("ingest")
    ingest.add_argument("first")
    ingest.add_argument("last", nargs="?")
    for cmd in ("sync", "restore", "verify"):
        sub = commands.add_parser(cmd)
        sub.add_argument("name")
        if cmd == "sync":
            sub.add_argument("first")
            sub.add_argument("last", nargs="?")
            sub.add_argument("--layers", nargs="+", choices=LAYERS, default=LAYERS)
            sub.add_argument("--base")
            sub.add_argument("--dry-run", action="store_true")
            sub.add_argument("--allow-write", action="store_true")
        if cmd == "restore":
            sub.add_argument("destination", type=Path)
    args = parser.parse_args()
    start = time.monotonic()
    log = audit(args.command, args.backend)
    report = args.report or Path("build") / (log["run_id"] + ".audit.json")
    if report.exists() or report.resolve().is_relative_to(args.root.resolve()):
        parser.error("Choose a new report file outside the lake")
    if hasattr(args, "name"):
        log["snapshot"] = args.name
    if args.command == "sync":
        log.update(dry_run=args.dry_run, base=args.base)
    try:
        execute(args, log)
        log["status"] = "conflict" if log.get("conflicts") else "ok"
    except Exception as error:
        log.update(status="failed", error=type(error).__name__)
        if args.command == "ingest":
            log["failed_transfers"] += 1
    log.update(
        completed=datetime.now(timezone.utc).isoformat(),
        seconds=round(time.monotonic() - start, 3),
    )
    report.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(report, log)
    print(
        f"{log['status']} | {log['examined']} examined | {log['uploaded']} uploaded | "
        f"{log['skipped']} skipped | {log['bytes_sent']} bytes sent | {report}"
    )
    if log.get("upload") is not None:
        print(
            json.dumps(
                {
                    k: log[k]
                    for k in (
                        "upload",
                        "present",
                        "changed",
                        "planned_bytes",
                        "estimated_requests",
                        "conflicts",
                    )
                },
                indent=2,
            )
        )
    if log["status"] != "ok":
        raise SystemExit(log.get("error", "Snapshot conflict"))


if __name__ == "__main__":
    main()
