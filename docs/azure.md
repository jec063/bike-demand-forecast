# Recoverable storage for the Citi Bike lake · 7C

[Mac and Azure walkthrough](azure-mac.md) · [Cost model](../reports/azure-costs.md) · [Verification record](../reports/azure-verification.md)

**Status** — tested on Linux with local files, Azurite Blob and mocked SDKs. No live Azure deployment or identity verification.

Start with the [offline exercise](#reproduce-offline). The Azure SDK adapters and Bicep templates remain available for optional future deployment. The roadmap requires no Azure subscription, student credits or billing information.

## Architecture and lineage

```mermaid
flowchart LR
  A[NYC source ZIP] --> B[Bronze active SHA and archive]
  B --> S[Silver accepted and quarantined trips by end month]
  S -->|Month and next month| G[Gold hours, days, summaries and targets]
  B & S & G --> C[DuckDB validation and file catalog]
  C -->|Only missing objects| O[Private lake filesystem]
  O -->|Check new bytes| M[Publish snapshot JSON with quality totals]
  M --> R[Stage download and validate]
  R --> L[New local lake directory]
  L -->|Silver| W[DuckDB and dbt warehouse]
  C --> J[Local JSON run report]
```

At main `ad62ac3` the [7A commands](lake.md) already handled active source versions, partition manifests, full create-only snapshots and checksum restore. Keep those commands for the original prefix format. The new CLI uses the same stores and build functions with a separate incremental index. Reserve `objects` and `snapshots` for it. No migration or remote compute is required.

```text
lake/
  objects/<file-sha256>/<bronze|silver|gold>/year=YYYY/month=MM/<relative-file>
  snapshots/<name>.json      # selection, paths, sizes, digests, schemas and quality
  staging/                   # reserved, optional expiry disabled
```

Only active Bronze versions go into new snapshots. Prior snapshots keep their own versions. Silver preserves trips and quarantine. Gold uses adjacent Silver trip hashes because rides can cross month boundaries. Matching input hashes are checked when upstream partitions are present. A partial selection can prove byte fidelity but cannot independently reconstruct missing upstream months. Run 7A validation before publishing a real range. For dbt restore all seven Silver months to a fresh directory, set `LAKE_ROOT` to its absolute path and follow the [warehouse guide](warehouse.md). Restore Bronze too for raw audits. Gold is derived independently of dbt.

## Identity and trust

```mermaid
flowchart TD
  U[Mac user] -->|az login| CLI[AzureCliCredential]
  H[Azure host] --> MI[ManagedIdentityCredential]
  D[Configured environment] --> DC[DefaultAzureCredential chain]
  CLI & MI & DC --> T[Microsoft Entra access token]
  T --> RB[Filesystem data role and network checks]
  RB --> DFS[DFS directories and reads]
  RB --> BL[Blob listings and conditional uploads]
  P[Deployment operator] --> ARM[Azure Resource Manager and Bicep]
  ARM --> RB
  E[Loopback development account] --> AZ[Azurite Blob only]
```

Use `LAKE_IDENTITY=cli` for a known interactive login, `managed` for a system-assigned workload identity or `default` for the SDK chain. Verify the selected identity and network path first. The template's single IP rule is for a laptop. Hosted workloads need approved networking. The Gen2 adapter uses [multi-protocol access](https://learn.microsoft.com/en-us/azure/storage/blobs/data-lake-storage-multi-protocol-access) to one account. `--backend blob` takes the Blob URL alone. Azure accepts only the expected public Azure HTTPS account hostname, without credentials or query parameters. Azurite uses a separate loopback development configuration.

## Reproduce offline

Use Python 3.12 from the project root. Choose new paths and one writer. None of these commands contacts Azure.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lake.txt
python -m lake.cloud --root ../tiny demo
bike_local() { python -m lake.cloud --root ../tiny --mirror ../mirror7 "$@"; }
bike_local config
bike_local sync jan 2030-01 --dry-run
bike_local sync jan 2030-01
bike_local sync jan 2030-01
bike_local inspect
bike_local verify jan
bike_local restore jan ../restored-jan
bike_local sync history 2030-01 2030-02 --layers silver --base jan
python -m unittest discover -s tests -v
```

The synthetic example builds two archives and January Gold. The second sync should send zero bytes. The history snapshot contains just six Silver files. `--base` compares overlapping paths for changes without inheriting any files. Select the entire desired range for a standalone updated view. Default layers are all three. A missing requested month fails closed.

For real local data use `python -m lake.cloud --root ../lake ingest 2026-02` to acquire or recheck a Bronze archive with an audit. Follow [7A](lake.md) to build and validate. A correction requires explicit `python -m lake --root ../lake ingest YYYY-MM --replace-sha256 APPROVED_DIGEST`, rebuilding affected Silver and both affected event months where available, then previewing a **new** name against the old one. Reuse unchanged paths by digest. Never edit an old index.

## Commit protocol and recovery

1. Build a partition allowlist, recompute digests and check counts with DuckDB. Inventory snapshot names and object sizes. A dry run reads metadata, reports planned payload and logical calls, and exits unsuccessfully on conflicts. It can incur remote read charges.
2. Upload missing files with create-only conditions. Download each new file and check its length and SHA-256. Unreferenced objects act as staging. Only the final index makes the snapshot consumable. Readers must use the index.
3. After interruption, rerun the same selection and name. Completed orphan files are read back before adoption. Retry transient errors with bounded backoff. Recovery restarts incomplete files from byte zero. No garbage collection or automatic deletion. A missing object can be recreated from identical source bytes. On a conflicting name choose a new one. For a corrupted existing object isolate the damaged store and rebuild into a clean mirror or filesystem after investigating.
4. `verify` compares against the local selection and downloads every file. `restore` needs only the index and objects, despite the required CLI root argument. It rechecks hashes, lengths, file set, schemas, counts and the departure, arrival and member totals across hourly, daily and station summaries. It renames a temporary sibling directory only after validation. Use an absent destination.

A fast rerun trusts committed digest paths and sizes. Run full verification to detect same-length corruption. Hashes do not authenticate an index replaced by a privileged writer. This is application-level immutability. There is no WORM policy, independent disaster replica or signed manifest. Inventory scans grow with history. Keep source trees stable and trusted.

## Observability

Each command writes `build/<run_id>.audit.json` or an unused `--report PATH` before the subcommand, outside the lake. The terminal summary gives counts and the report path. JSON includes UTC times, elapsed seconds, logical endpoints, payload bytes, retries, failed transfers and validation or exception class. File counts exclude the commit marker, bytes include it. Retry counters exclude SDK-internal attempts. Estimates exclude pagination, directory calls and chunking. Validation failures are distinct from transport failures. A killed process may leave no final report. Keep reports private and investigate failed runs or unexpected byte growth before repeating them.
