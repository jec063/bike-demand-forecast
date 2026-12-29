"""Acquire immutable monthly NYC archives and atomically activate one version."""
import csv
import hashlib
import json
import re
import shutil
import tempfile
import time
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree
from zipfile import ZipFile

from pipeline import CSV_COLUMNS, ROOT, SOURCE_BUCKET, check_archive

PINS = {s["month"][:7]: s for s in json.loads((ROOT / "sources.json").read_text())}
PINS.update(json.loads((ROOT / "lake/pins.json").read_text()))


def partition(root, month):
    datetime.strptime(month + "-01", "%Y-%m-%d")
    if not re.fullmatch(r"\d{4}-\d{2}", month):
        raise ValueError("Expected YYYY-MM")
    return root / f"year={month[:4]}" / f"month={month[5:]}"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def atomic_json(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as f:
        json.dump(data, f, indent=2)
    Path(f.name).replace(path)


def inspect_zip(path, stem, parts=None):
    with ZipFile(path) as archive:
        names = archive.namelist()
        expected = [f"{stem}_{i}.csv" for i in range(1, (parts or len(names)) + 1)]
        if not names or sorted(names) != sorted(expected):
            raise ValueError("Unexpected ZIP members")
        for name in expected:
            if archive.getinfo(name).file_size > 1024**3:
                raise ValueError("Oversized CSV part")
            with archive.open(name) as stream:
                header = next(csv.reader([stream.readline(8192).decode("utf-8-sig")]))
                if len(header) != len(set(header)) or not set(CSV_COLUMNS) <= set(header):
                    raise ValueError("Incompatible CSV schema")
                while stream.read(1024**2):
                    pass
        return expected


def discover(month):
    """Look up the exact NYC key, excluding Jersey City and other exports."""
    partition(Path("."), month)
    prefix = month.replace("-", "") + "-"
    url = f"{SOURCE_BUCKET}?list-type=2&prefix={prefix}"
    with urlopen(url, timeout=30) as response:
        listing = ElementTree.parse(response)
    for entry in listing.findall("{*}Contents"):
        key = entry.findtext("{*}Key")
        if key == prefix + "citibike-tripdata.zip":
            return key, int(entry.findtext("{*}Size"))
    raise FileNotFoundError(f"No monthly NYC archive for {month}")


def acquire(root, month, replacement=None, *, on_retry=None):
    folder = partition(root / "bronze", month)
    folder.mkdir(parents=True, exist_ok=True)
    active = folder / "active.json"
    if active.exists() and not replacement:
        meta = json.loads(active.read_text())
        check_archive(folder / meta["sha256"] / meta["file"], meta)
        return meta
    stem = month.replace("-", "") + "-citibike-tripdata"
    name = stem + ".zip"
    url = SOURCE_BUCKET + "/" + name
    pin = PINS.get(month) if not replacement else None
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp) / name
        for attempt in range(3):
            try:
                expected_size = pin["bytes"] if pin else discover(month)[1]
                with urlopen(url, timeout=120) as response, path.open("wb") as out:
                    shutil.copyfileobj(response, out, 1024**2)
                    if expected_size != out.tell():
                        raise IOError("Short download")
                break
            except (OSError, HTTPException):
                if attempt == 2:
                    raise
                if on_retry:
                    on_retry()
                time.sleep(2**attempt)
        sha = digest(path)
        if pin:
            check_archive(path, pin)
        if replacement and replacement != sha:
            raise ValueError("Replacement checksum mismatch")
        members = inspect_zip(path, stem, pin and pin["parts"])
        meta = dict(month=month, file=name, url=url, bytes=path.stat().st_size,
                    acquired=datetime.now(timezone.utc).isoformat(), sha256=sha,
                    parts=len(members), members=members)
        version = folder / sha
        version.mkdir(exist_ok=True)
        if (version / name).exists():
            check_archive(version / name, meta)
        else:
            path.replace(version / name)
        manifest = version / "manifest.json"
        if manifest.exists():
            meta = json.loads(manifest.read_text())
        else:
            atomic_json(manifest, meta)
        atomic_json(active, meta)
        return meta
