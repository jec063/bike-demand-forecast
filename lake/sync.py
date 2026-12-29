"""Create-only object transfers with a final immutable snapshot manifest."""

import json
import re
import tempfile
import time
from pathlib import Path

from lake.bronze import digest
from lake.catalog import catalog


def index_key(name):
    if not re.fullmatch("[A-Za-z0-9_-]{1,80}", name):
        raise ValueError("Invalid snapshot name")
    return f"snapshots/{name}.json"


def object_key(key, info):
    if not re.fullmatch(
        r"(bronze|silver|gold)/year=\d{4}/month=\d{2}/([a-f0-9]{64}/)?[a-zA-Z0-9_-]+\.(json|parquet|zip)",
        key,
    ) or not re.fullmatch("[a-f0-9]{64}", info["sha256"]):
        raise ValueError("Invalid snapshot entry")
    return f"objects/{info['sha256']}/{key}"


def transfer(store, method, key, path, log):
    for attempt in range(3):
        try:
            if method == "put":
                store.put(key, path)
                log["bytes_sent"] += path.stat().st_size
            else:
                with path.open("wb") as out:
                    store.get(key, out)
                log["bytes_received"] += path.stat().st_size
            return
        except Exception as error:
            transient = isinstance(error, (TimeoutError, ConnectionError)) or getattr(
                error, "status_code", None
            ) in (408, 429, 500, 502, 503, 504)
            if not transient or attempt == 2:
                log["failed_transfers"] += 1
                raise
            log["retries"] += 1
            time.sleep(2**attempt)


def read_index(store, name, log):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "index"
        transfer(store, "get", index_key(name), path, log)
        data = json.loads(path.read_text())
        if data["version"] != 1 or not data["files"]:
            raise ValueError("Invalid manifest")
        for key, info in data["files"].items():
            object_key(key, info)
        return data


def download(store, key, info, path, log):
    transfer(store, "get", object_key(key, info), path, log)
    if path.stat().st_size != info["size"] or digest(path) != info["sha256"]:
        raise ValueError("Remote checksum mismatch")


def sync(root, store, name, layers, months, log, dry_run=False, base=None):
    marker = index_key(name)
    data = catalog(root, layers, months)
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    indexes = store.inventory("snapshots")
    existing = read_index(store, name, log) if marker in indexes else None
    previous = read_index(store, base, log) if base else existing
    remote = store.inventory("objects")
    conflicts = []
    if existing and existing != data:
        conflicts.append(marker)
    upload, skipped, changed = [], [], []
    for key, info in data["files"].items():
        obj = object_key(key, info)
        if previous and key in previous["files"] and previous["files"][key] != info:
            changed.append(key)
        if obj not in remote:
            upload.append(key)
        elif remote[obj] != info["size"]:
            conflicts.append(key)
        else:
            skipped.append(key)
    adopted = [
        key
        for key in skipped
        if not previous or previous["files"].get(key) != data["files"][key]
    ]
    log.update(
        examined=len(data["files"]),
        upload=upload,
        present=skipped,
        changed=changed,
        skipped=len(skipped),
        conflicts=conflicts,
        quality=data["quality"],
        planned_bytes=sum(data["files"][k]["size"] for k in upload)
        + (0 if existing else len(encoded)),
        estimated_requests=dict(
            lists=2,
            writes=len(upload) + int(not existing),
            reads=int(bool(existing)) + int(bool(base)) + len(upload) + len(adopted),
        ),
    )
    if dry_run:
        log["validation"] = "source checked, remote inventory only"
        return
    if conflicts:
        raise FileExistsError("Immutable snapshot conflict")
    with tempfile.TemporaryDirectory() as tmp:
        check = Path(tmp) / "check"
        for key in upload:
            info = data["files"][key]
            source = root / key
            if digest(source) != info["sha256"]:
                raise ValueError("Source changed during transfer")
            transfer(store, "put", object_key(key, info), source, log)
            log["uploaded"] += 1
            download(store, key, info, check, log)
        if not existing:
            # Verify orphaned objects from interrupted runs before adopting them.
            for key in adopted:
                download(store, key, data["files"][key], check, log)
            check.write_bytes(encoded)
            transfer(store, "put", marker, check, log)
    log["validation"] = (
        "new uploads read back, committed objects reused by digest key and size"
    )


def recover(store, name, log, destination=None, source=None):
    data = read_index(store, name, log)
    log["examined"] = len(data["files"])
    if source is not None and data != catalog(source, data["layers"], data["months"]):
        raise ValueError("Local source differs")
    if destination is not None:
        if destination.exists():
            raise FileExistsError(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
    parent = destination.parent if destination is not None else None
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        stage = Path(tmp) / "restore"
        for key, info in data["files"].items():
            path = stage / key
            path.parent.mkdir(parents=True, exist_ok=True)
            download(store, key, info, path, log)
        if catalog(stage, data["layers"], data["months"]) != data:
            raise ValueError("Restored partition mismatch")
        if destination is not None:
            if destination.exists():
                raise FileExistsError(destination)
            stage.rename(destination)
    log.update(
        quality=data["quality"],
        validation="SHA-256, sizes, schemas and partition totals passed",
    )
