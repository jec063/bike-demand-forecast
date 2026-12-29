# Citi Bike lake · Milestone 7A

[Engineering results](../reports/lake_engineering.md) · [Executed notebook](../notebooks/station_activity.ipynb) · [Quality](../reports/lake_quality.md) · [Benchmark](../reports/lake_benchmark.md)

```mermaid
flowchart LR
  S[NYC monthly trip histories] -->|Discover and verify| B[Bronze ZIP and SHA-256 manifest]
  B -->|CSV parts and typed SQL| V{Validation}
  V -->|Accepted| T[Silver trips by end month]
  V -->|Review| Q[Quarantine and source row]
  T -->|Two adjacent archives| H[Gold station hours by event month]
  H --> D[Daily and station summaries]
  H --> F[Covered targets and lag panel]
  H --> A[Notebook and SQL analysis]
  B --> M[Versioned snapshot]
  T --> M
  Q --> M
  H --> M
  D --> M
  F --> M
  M --> L[Local mirror or Azure Blob or ADLS Gen2]
```

## Local run

Use Python 3.12 on Linux or macOS. Allow 8 GB free for the example, including temporary space. Run one writer at a time from the repository root. The default sibling directory is `../lake`. Use an absolute LAKE_ROOT outside Git to relocate it. The lake uses the project's DuckDB dependency. The extra packages enable Azure transfers and notebook execution.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lake.txt
python -m lake discover 2025-09 2026-03
python -m lake run 2025-09 2026-02
python -m lake quality 2025-09 2026-02
python -m lake query 2025-09 2026-02 --sql investigate
python -m lake query 2025-09 2026-02 --sql profile
python -m lake panel 2025-09 2026-02 6140.05 ../panel.parquet
python -m lake benchmark 2026-02
python -m unittest discover -s tests -v
python - <<'PY'
import nbformat
from nbclient import NotebookClient
path = 'notebooks/station_activity.ipynb'
book = nbformat.read(path, as_version=4)
NotebookClient(book, kernel_name='python3', timeout=120).execute()
nbformat.write(book, path)
PY
```

The notebook uses the example dates. The benchmark downloads three fresh copies sequentially in disposable directories. Its lake scan uses every Silver partition present. Run it in the example lake for comparable results.

### Backfill or repair

```sh
python -m lake ingest 2025-10
python -m lake silver 2025-10 2025-11
python -m lake gold 2025-10 --rebuild
python -m lake validate 2025-10
```

Ranges are inclusive. Ingest and Silver take archive months. Run, Gold, validation, quality and queries take event months. Run automatically adds the following end month and validates the result. Silver acquires absent archives. Discovery checks the exact NYC key and size in the public S3 listing. Pinned downloads use the existing sources.json plus lake/pins.json. Other months use the listing and establish a local checksum on first use. Independently verify a new checksum before relying on an unpinned month. The supported format is the modern monthly NYC ZIP with consecutive numbered CSV parts.

To activate an upstream correction, independently obtain its SHA-256 and run `python -m lake ingest 2025-11 --replace-sha256 "$VERIFIED_SHA256"`, then `python -m lake run 2025-10 2025-11`. Both event months depend on that archive. Earlier content stays addressable. A damaged cached ZIP fails verification. Move the damaged version outside the lake before retrieving the verified version again.

The downloader streams 1 MiB blocks, retries transfer failures up to three attempts with 1 and 2 second waits, checks length, known hashes and member CRCs, and reads only expected names into a fixed temporary path. The unpacked limit is 1 GiB per part. Required headers are matched by name. Reordering and additional fields are supported, with extras logged. Missing or repeated fields, invalid CSV structure and empty parts stop the build. The original ZIP preserves unmapped fields.

## Contracts and lineage

Under each layer use `year=YYYY/month=MM/`. Read each named dataset separately with a file glob such as `silver/year=*/month=*/trips.parquet`. The month in Silver refers to ride end. Gold assigns each endpoint to its own event month. IDs stay strings, including trailing zeros. Each partition contains a single Zstd Parquet file per relation. This keeps station and day filters inside columns and avoids thousands of small partitions. Project only needed columns and filter Hive keys for file pruning. Small summary files favor simple monthly replacement. Larger deployments can compact adjacent periods after benchmarking.

| Object | Unique key and grain | Fields and types |
| --- | --- | --- |
| Bronze SHA directory | Archive month and SHA-256 | Original ZIP, manifest.json with URL, UTC acquisition string, month, name, digest, integer bytes and parts, member list. active.json selects one version per month |
| Silver trips | One accepted ride per ride_id across validated range | VARCHAR ride_id, rideable_type, member_casual, start/end station names and IDs. Local TIMESTAMP started_at and ended_at. DOUBLE start/end lat and lng, duration_seconds. INTEGER source_part and BIGINT source_row (one-based CSV data record) |
| Silver quarantine | Archive hash, source_part, source_row | Same typed fields, nullable, plus VARCHAR reason. Recover original text from Bronze |
| Silver and Gold manifest.json | One per layer and month | JSON input digest array, output filename to SHA map, counts. Silver also stores member counts, added headers, missing and failure counts |
| Gold hourly | station_id and hour_local | VARCHAR station, TIMESTAMP hour and available_local, BIGINT departures, arrivals and member departures (members). Includes hours with either flow |
| Gold daily | station_id and day | DATE day, BIGINT departures, arrivals, members, net_out and DOUBLE active_day_mean_7d |
| Gold summary | station_id within month | BIGINT departures, arrivals, members, weekend departures (nullable), peak departures, demand_rank and imbalance_rank. DOUBLE active_hour_sd |
| Gold targets | station_id and hour_local | Positive covered BIGINT departures and TIMESTAMP available_local |
| Panel export | Requested station_id and hour_local | TIMESTAMP hour and availability, BIGINT actual and nullable weekly_lag |

[SQL models](../sql/lake) separate typing, hourly flows, daily windows, monthly rankings, target eligibility and panel construction. Each Gold manifest references two Silver trip digests followed by hourly, daily, summary and targets SQL digests. Silver references Bronze and clean.sql. Outputs are staged on the same filesystem and the manifest is replaced last. Interrupted or stale outputs fail validation or rebuild on rerun. After a hard stop remove abandoned temporary directories only when no writer is active. Readers should use validated snapshots. Changes to Python transformation semantics require `--rebuild`.

### Interpretation and quality

- Validate 16 uppercase hexadecimal ride IDs, category allowlists, finite timestamps, end month, nonnegative wall durations up to seven days, world coordinate bounds and station tokens containing letters, digits, dots, underscores or hyphens. A null endpoint ID excludes only that endpoint from station totals. Null coordinates are allowed. Rows with repeated IDs within a month all go to quarantine. Duplicates across active months fail range validation. Each row gets one reason, with duplicates first. Missing counts refer to typed fields before quarantine, including failed casts.
- Reconcile source rows to accepted and rejected counts. Verify archive and output digests, Gold keys and hourly station references to monthly summaries. Gold builds reconcile both flows to eligible Silver endpoints. A volume change above 50% triggers review. Neither volume nor checksums prove complete upstream reporting.
- Use America/New_York wall time. Hourly analytics combine repeated fall hours. Targets exclude clock-change dates and require all twelve five-minute bins to have known-station departures. Build the panel for a station selected in advance. Only covered hours receive zeros. Weekly lags join by exact local timestamp after the latest recorded end and source hour close. Archive availability is a retrospective assumption. For historical model comparisons keep using the original forecast pipeline and its frozen selection and timing rules.
- Daily rolling means cover active days within the prior six calendar days plus today, resetting monthly. Volatility uses hours with either flow. Profile compares observed system hours by day type and hour using departure-weighted member shares. Investigate ranks demand, absolute imbalance and active-hour variability. Net out means departures minus arrivals. Station aliases, inventory and redistribution require separate evidence.

## Snapshot transport

Compute runs locally. Store and restore complete snapshots using one of three adapters. Use a new prefix for every attempt. The index commits last, and restore checks SHA-256 before activating a new directory. Keep mirrors outside the source tree. Validate before copying.

```sh
export LAKE_MIRROR="$PWD/../mirror"
python -m lake snapshot local run01
python -m lake --root ../restored restore local run01
```

For Blob use a pre-existing container and set LAKE_CONTAINER and LAKE_ENDPOINT to the container name and account URL such as `https://ACCOUNT.blob.core.windows.net`. For Gen2 use a hierarchical namespace account, existing filesystem and DFS URL `https://ACCOUNT.dfs.core.windows.net`. Use DefaultAzureCredential with an authorized developer login or managed identity, data-plane read/write permissions and applicable directory traversal ACLs. Keep credentials out of Git. Unset AZURITE_CONNECTION_STRING for Azure. Replace `local` with `blob` or `gen2` in the transfer commands. For incremental transfers, optional infrastructure templates and access controls see the [7C guide](azure.md).

For the integration test install Azurite 3.38.0 via npm, start `azurite-blob --skipApiVersionCheck --location ../azdata` on loopback, set AZURITE_CONNECTION_STRING from the emulator's documented development configuration and LAKE_CONTAINER to a disposable container name. Create it once with `python -c 'from lake.storage import Blob; Blob().client.create_container()'`. Run `python -m unittest discover -s tests -p test_lake.py -v`. The test uses a unique prefix and synthetic ZIP. Remove the disposable emulator directory after stopping it. Azure identity, DFS paths, HNS permissions and cloud performance need separate Azure verification.

## Data attribution and publication

The [official NYC trip histories](https://citibikenyc.com/system-data) are supplied by Lyft Bikes and Scooters, LLC under the [data sharing policy](https://citibikenyc.com/data-sharing-policy). This independent analysis includes aggregate findings and small examples. Obtain the original files from the provider and keep archives and lake snapshots private. The policy restricts redistribution as a standalone dataset. No affiliation or endorsement is implied. Dependencies are installed from their package registries under their respective licenses.
