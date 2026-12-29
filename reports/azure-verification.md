# 7C verification record

Baseline reviewed at `ad62ac3bca53f4c733852601c32ff20d17881f4d`. The 7A adapters, local lake, manifests and full snapshot commands remain in use. The 7B warehouse still consumes local Silver Parquet and JSON via `LAKE_ROOT`. The 7C branch adds Bicep, credential selection, conditional writes, partition catalogs, incremental sync, audit reports and staged recovery.

| Component | Implemented | Tested locally | Azurite Blob | Mocked | Genuine Azure | Manual action or gap |
|---|---|---|---|---|---|---|
| Group, HNS, firewall, encryption, role and optional expiry | Yes | Bicep build and parameters | — | — | Unverified | Authorized what-if and deployment |
| CLI, default and managed identities | Yes | Configuration checks | — | Selection and denied access | Unverified | Confirm tenant, identity and RBAC |
| Legacy full snapshots | Existing | Pass | Pass | — | Unverified | Live permissions |
| Incremental plan, upload, rerun, backfill | Yes | Pass | Pass | Gen2 calls | Unverified | Real DFS and Blob round trip |
| Checksums, schemas, totals and restore | Yes | Real February and fixtures | Synthetic | — | Unverified | Download live objects |
| Corrections, interruption and corruption | Yes | Fault injection | — | Retry | Unverified | Service-specific failures |
| Reports and monitoring | Yes | JSON and summary | JSON and summary | Redaction | Unverified | Portal metrics and invoice |
| Forecasts, browser and dbt | Existing | Regressions pass | — | — | — | No model refit |
| Mac guide and student access | Written | Linux commands only | — | — | Unverified | Confirm Mac setup and eligibility |

A dash indicates no test in that environment. No subscription, cloud deployment, Azure screenshots or observed charges are claimed.

## Test environments

The [GitHub Actions workflow](https://github.com/jec063/bike-demand-forecast/actions/workflows/verify.yml) runs offline Python tests including SDK mocks, Chromium, dbt fixtures and SQL lint. The two Azurite tests and the live Gen2 test are opt-in and skipped there. The emulator results and Bicep compilation below come from separate local runs. Future project work requires no Azure account.

## Results

- Offline suite ran 50 tests with 47 passes and three intentional skips. With Azurite 3.38.0, 49 passed including both Blob integrations. Only the explicit live Gen2 test was skipped. Five Chromium dashboard tests passed.
- The dbt fixture compiled 21 models, passed three 84-node builds and a standalone 63-test run. A corrected partition changed the fingerprint. The final intentionally broken fixture triggered both expected failures, `duplicate_rides` and `valid_hours`. These are negative controls.
- Bicep CLI 0.50.24 compiled both files locally. This checks syntax and types. It cannot confirm regional support, name availability, deployment permissions or policy.
- A fresh Azurite container accepted 11 synthetic January files plus the index, 13,946 bytes sent. The repeat skipped 11 and sent zero bytes. A January–February Silver backfill reused three files and uploaded three, sending 7,442 bytes. Both verification and restore succeeded for January.
- Controlled local failure on the fourth object left three verified objects and no snapshot. A second run adopted all three, uploaded eight more and committed. Full verification succeeded. Reproduce with `python -m unittest discover -s tests -p test_cloud.py -k interrupt -v`.
- The local catalog examined 72 active files totaling 5,050,166,031 bytes. February 2026 Silver and Gold were copied locally and independently verified and restored. Eight files plus index transferred 52,360,776 bytes. The restored data had 1,219,436 accepted trips, eight rejected rows, 600,136 station-hours, 55,203 station-days, 2,276 station summaries and 452,289 target rows. Three Gold grains agreed on 1,218,581 departures, 1,211,378 arrivals and 1,109,997 member departures. Silver is keyed by end month and Gold by event month with known station IDs, so those totals need not match accepted trips.

## Reproduce the checks

Follow the [offline](../docs/azure.md) and [emulator](../docs/azure-mac.md) instructions. For the separate regression suites install the existing pinned dependencies in the activated environment.

```sh
python -m pip install -r requirements-browser.txt -r requirements-warehouse.txt
python -m playwright install chromium
python -m unittest discover -s tests/browser -v
DBT_SEND_ANONYMOUS_USAGE_STATS=false python warehouse/check_incremental.py
```

For the real-data parity check use the [validated local lake](../docs/lake.md) and fresh paths.

```sh
bike_feb() { python -m lake.cloud --root ../lake --mirror ../feb-mirror "$@"; }
bike_feb sync feb 2026-02 --layers silver gold
bike_feb verify feb
bike_feb restore feb ../feb-restore
```

The [cost analysis](azure-costs.md) and [manual guide](../docs/azure-mac.md) cover the remaining approval boundary. Keep the optional integration test disabled in CI.
