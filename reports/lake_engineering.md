# Milestone 7A · Citi Bike lake engineering results

[Architecture and runbook](../docs/lake.md) · [Quality details](lake_quality.md) · [Measurements](lake_benchmark.md) · [Executed analysis](../notebooks/station_activity.ipynb)

## Scope and evidence

The local run processed **seven consecutive NYC end-month archives**, September 2025 through March 2026. Six complete calendar windows were built for station analytics from September through February, including the October and December evaluation months. March supplies late endings and is excluded from Gold event dates. The workspace started with 7.5 GiB available. About 1.8 GiB remained for rebuilds, temporary CSVs and benchmarks. Twelve archives exceeded practical storage capacity.

| Measure | Observed |
| --- | ---: |
| Source records | 21,509,607 |
| Accepted | 21,508,661 |
| Quarantined | 946 |
| Duplicate ride IDs detected | 0 |
| Distinct Silver station IDs across either endpoint | 2,409 |
| Distinct Gold station IDs | 2,386 |
| Active station-hours | 5,311,037 |
| Known-station departures | 18,552,189 |
| Known-station arrivals | 18,505,927 |
| Bronze ZIP bytes | 4,197,741,787 |
| Silver Parquet bytes including quarantine | 779,145,617 |
| Gold Parquet bytes | 73,259,193 |

Counts describe identifiers. Physical station identity requires reconciliation. Storage totals exclude metadata and temporary work. Bronze and Silver have different schemas and retention semantics. The benchmark below compares equivalent tabular records.

## Validation and operational findings

All accepted IDs were unique across the seven archives. We quarantined 464 rows with station tokens outside the allowlist and 482 duration exceptions. The latter all fell on the November 2 clock change. Some station labels appear to be shop or demo locations. Review those records before expanding the allowlist. Missing station IDs affected 11,888 starts and 66,273 ends before quarantine. March volume rose from 1.22 million to 2.95 million rows, triggering a review flag. The cause remains open.

Mean departures peaked at 17:00 on weekdays (10,678) and 14:00 on weekends (7,381). Members accounted for 86.9% of weekday and 79.1% of weekend departures. Station 6140.05 led with 71,561 departures. Station 5329.03 had the highest active-hour standard deviation at 20.21 departures. The two largest opposing flow differences share the name E 17 St & Broadway. A possible trailing-zero alias would reduce them to just 443 net arrivals if combined. Preserve the original strings pending station registry review. Trip records alone cannot establish bike shortages.

## Performance and incremental behavior

A Linux x86-64 container exposed an AMD EPYC 9V74, two CPU equivalents and 8 GiB memory. The benchmark used DuckDB 1.4.4 and two threads across the seven Silver partitions. February's 1,219,436 accepted rows occupied 257,919,651 bytes as CSV and 44,848,517 bytes as Parquet. Median membership aggregation took 296.21 ms and 15.86 ms respectively. End-time filtering took 25.84 ms across the lake and 24.92 ms with explicit partition predicates. This small difference overlaps trial variability. Retain the monthly layout and revisit pruning at larger scale.

Three fresh February network-to-Silver builds had a median of 10.00916 seconds. Their three checksum-verified cache hits took 0.19674 seconds at the median. Peak process RSS was 654.4 MiB for the benchmark. A separate full range rerun reused the existing partitions and passed validation. The exported panel for 6140.05 contained 4,279 covered hours, 535 zero counts and 4,084 available weekly lags.

## Audit and verification

The starting main commit was e07a1cf. Local branch `feature/data-lake-foundation` adds ingestion and models at f7f51f2 and the CLI, tests, notebook and reports at 2087e15. The bundle head includes documentation. The lake reuses pipeline.py source constants, schema, checksum checks and the existing source pins. The existing DuckDB selection, lag availability, backtesting, interval calibration, latency experiments, dashboard and ranking paths remain independent. The October snapshot regression reproduces ten stations and 740 matched ranking hours, with 89.6% boosted and 85.6% weekly top-three capture. The historical model fits were not rerun.

| Evidence | Status |
| --- | --- |
| Local Linux, genuine public archives | Discovery, checksums, ingestion, quality, SQL, panel, benchmark and notebook executed |
| Synthetic fixtures | Corrupt ZIP, schema error, retries, corrected version, missing output recovery, idempotency, duplicates, nulls, invalid values, boundaries, unavailable lag and local snapshot tested |
| Azurite Blob 3.38.0 | Synthetic upload, index, download, checksum and restore passed locally with API version check disabled |
| Real Azure Blob and ADLS Gen2 | SDK adapters implemented. Identity, ACLs and genuine service operations unverified |
| Automated checks | 36 Python tests including Azurite and five Chromium tests passed locally. Existing Actions discovery includes the lake fixtures and skips Azurite without its environment variable |
| Other environments | Hosted CI for this branch, macOS and distributed execution unverified |

## Handoff to 7B

The monthly inputs, separately named SQL models, key contracts and reconciliation checks are ready for a dbt prototype. Start with the hourly endpoint join and compare output keys and totals against these partitions. Resolve station aliases before using imbalance for operational decisions. Shared concurrent writers, cloud orchestration, Spark, BI and live feed validation remain future work.

For the February workload above, the measured storage reduction was 82.6% (one minus the Parquet-to-CSV byte ratio). The ratio of median aggregation times was 18.7× (CSV divided by Parquet). Cached Bronze and Silver ingestion took 98.0% less time than a fresh network download and build. These comparisons describe the stated dataset, machine, cache and query only. [Trial timings and method](lake_benchmark.md)
