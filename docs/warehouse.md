# Warehouse guide · 7B

[Model and column contracts](../warehouse/models/contracts.yml) · [KPI definitions](kpis.md) · [Evidence](../reports/warehouse.md) · [Notebook](../notebooks/warehouse.ipynb)

## Run locally

Start with Python 3.12 and the [7A lake](lake.md). Use an absolute LAKE_ROOT if relocating the lake. Keep the example root dedicated to the seven archive months. From the repository root run the following.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-warehouse.txt
python -m lake run 2025-09 2026-02
python -m lake validate 2025-09 2026-02
python warehouse/raw_audit.py
cd warehouse
dbt debug
dbt compile
dbt build --full-refresh
dbt build
dbt test
dbt docs generate --static
python reconcile.py
dbt docs serve
```

Run dbt from warehouse so the project profile and relative paths resolve. The dev database defaults to bike.duckdb, with BIKE_DB as an override. Set BIKE_TEST_DB for an independent test profile. The [DuckDB adapter compatibility notes](https://github.com/duckdb/dbt-duckdb#readme) describe Python dbt Core 1.8+ and DuckDB 1.4.4+. These pins use the Python adapter. The [current dbt setup page](https://docs.getdbt.com/docs/core/connect-data-platform/duckdb-setup) also describes the separate v2 bundled adapter.

From the repository root run `python warehouse/check_incremental.py` for the disposable fixture, `python warehouse/measure.py` for three builds against genuine Silver, and `cd warehouse` then `sqlfluff lint models tests` for dbt-templated DuckDB lint. Install requirements-browser.txt for the existing browser suite. The fixture explicitly expects the last two dbt checks to fail and verifies their statuses. It requires no public archives. The benchmark requires the lake. To rerun the notebook from the root with the environment active use the following.

```sh
python - <<'PY'
import nbformat
from nbclient import NotebookClient
from nbconvert import HTMLExporter
from pathlib import Path
path = Path('notebooks/warehouse.ipynb')
book = nbformat.read(path, as_version=4)
NotebookClient(book, kernel_name='python3', timeout=120).execute()
nbformat.write(book, path)
Path('../warehouse.html').write_text(HTMLExporter(exclude_input=True).from_notebook_node(book)[0])
PY
```

## Grain and dependencies

```mermaid
flowchart LR
  R[Silver rides] --> S[stg_trips]
  A[Silver manifests] --> Q[stg_audits]
  S --> T[fct_trips]
  T --> E[int_events]
  E --> H[fct_station_hourly]
  Q --> H
  H --> D[fct_station_daily]
  S --> I[int_station_evidence]
  I --> L[dim_station]
  S --> C[Member and rideable dimensions]
  H --> P[Peak and volatility]
  X[Date and hour dimensions] --> P
  D --> M[Station performance]
  M --> F[Station flow]
  M --> N[Monthly demand]
  D --> N
  L --> U[Identity review]
  F --> U
  Q --> V[Data quality]
  S --> V
  T --> B[Membership behaviour]
  H --> W[int_forecast_history]
```

The contracts file defines each model's key, fields and null exceptions. Use dbt docs for physical lineage. The following join rules define logical relationships.

- The two staging views read accepted records and monthly audit JSON. Archive month is the end month. Source counts include rejected records only in audit totals. March 2026 supplies carryover. Seven-day maximum durations bound the lookback. Trips touching September 1 through February 28 enter the trip view, with one row per ride. Apply the window independently to each endpoint. A trip can contribute one start, one end, both or neither to station counts. Nullable station IDs stay strings.
- Join fct_trips twice to dim_station using start_station_id and end_station_id as separate roles. Use left joins. Join start_day and end_day separately to dim_date.day and start_hour and end_hour to dim_time.clock_hour. Join member_casual and rideable_type to same-named keys. Stable single-column natural keys avoid additional surrogate lookup tables. Source station IDs represent labels in the export, with uncertain physical identity.
- int_events is a bag of identified endpoints, keyed conceptually by ride and role before projection. The incremental station-hour fact combines roles in one aggregation. Its station_id references dim_station. Derive date and clock hour from hour_local. Daily and station marts reuse station_id. Daily day references dim_date. Monthly event_month is the first day. Segments reuse member_casual. The review mart uses two station roles. The quality mart uses archive_month. Peak profiles have a day-type flag and clock_hour. Dimensions and marts are rebuilt tables. Station evidence is an aggregated table across the seven archives. Other intermediate models are views.
- New York local timestamps have no offset. Repeated November hours collapse, and 7A quarantines negative elapsed durations. int_forecast_history demonstrates exact prior-week matching with settlement cutoffs for observed rows. For zero filling, coverage and clock-change exclusions use the 7A panel. Monthly ranks, lead fields, retrospective dimensions and summaries are descriptive. Keep them out of historical prediction features.

## Refresh contract

Run one writer at a time with stable, validated Silver inputs. The hourly pre-hook compares SHA-256 file hashes in the seven manifests to a transaction-local comparison with the last successful checkpoint. The affected set includes each changed end month and the prior month. DuckDB deletes all old rows in those event months and appends freshly grouped rows, including contributions from unchanged adjacent archives. The post-hook records current hashes in the same transaction. This handles disappearing keys and moves across hours. SQL changes, window changes or lost checkpoints require a full refresh. The incremental filter limits rewritten output. Event discovery can still scan multiple input files. All other tables rebuild, and tests scan history.

For corrections use 7A’s versioned replacement procedure, rebuild dependent 7A partitions and validate the range before dbt build. Missing archives are validation failures. An empty valid replacement and an absent archive are distinct conditions. A downstream test failure can leave individual dbt models committed. Treat only a successful full build and validation as publishable. Run the complete graph after corrections. Reconciliation uses independent 7A files and checks equal counts and availability by key. The daily rolling measure intentionally crosses month boundaries while 7A restarts monthly.

## Station review protocol

Preserve the exact ID, including decimal zeros. Generate candidate pairs by stripping trailing zeros only from decimal strings with a nonempty fractional remainder. Audit literal CSV fields in both roles using raw_audit.py. Read raw_evidence.csv as text. Compare labels, first and last timestamps and monthly role centroids in int_station_evidence. The distance approximation uses 111 km per latitude degree and 84 km per longitude degree. Each monthly role and label group receives equal weight. Different modal labels or a separation over 100 m flag conflicts. All remaining hypotheses stay unresolved. A date-range overlap does not establish simultaneous service. Missing coordinates imply unknown proximity.

Confirmation requires a dated registry or operator crosswalk, source URL, effective dates and reviewer decision. Store any future approved mapping separately with non-overlapping intervals, then compare original and mapped results. No authoritative approvals were available. The current model never collapses identities. A name or location change is an investigation lead. Short moves, shared docks and ID reuse may evade this screen.
