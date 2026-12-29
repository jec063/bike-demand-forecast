"""Build a disposable warehouse and replay one archive invalidation."""
import os
import resource
import subprocess
import tempfile
import time
from pathlib import Path

import duckdb

from check_incremental import fingerprint


def measure(tmp):
    path = tmp / "measurement.duckdb"
    env = dict(os.environ, BIKE_DB=str(path), DBT_TARGET_PATH=str(tmp / "compiled"))
    reference = None
    for mode in ("full", "invalidate October", "unchanged"):
        if mode == "invalidate October":
            with duckdb.connect(str(path)) as db:
                db.execute("delete from bike_checkpoint where archive_month='2025-10-01'")
        start = time.perf_counter()
        args = ["dbt", "build"]
        if mode == "full":
            args.append("--full-refresh")
        subprocess.run(args, check=True, env=env)
        elapsed = time.perf_counter() - start
        current = fingerprint(path)
        print("Measurement", mode, round(elapsed, 3), path.stat().st_size, current,
              resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss, flush=True)
        if reference is not None and reference != current:
            raise ValueError("Hourly results drifted")
        reference = current


if __name__ == "__main__":
    os.chdir(Path(__file__).parent)
    with tempfile.TemporaryDirectory() as tmp:
        measure(Path(tmp))
