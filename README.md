# Citi Bike | Data Engineering, Analytics and Demand Forecasting

[![Python, Chromium and dbt verification](https://github.com/jec063/bike-demand-forecast/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/jec063/bike-demand-forecast/actions/workflows/verify.yml)

How many trips will leave a station in the next hour? This project follows **21.5 million NYC trip records** through a data lake and dimensional warehouse, then explores how station identity and reporting delays affect decisions. A separate historical forecasting experiment compares a weekly baseline with gradient boosting at ten stations.

[Run the demo](#run-the-demo) · [Explore the analysis](notebooks/warehouse.ipynb) · [Open the dashboard guide](FORECASTING.md#october-forecast-dashboard) · [Reproduce the warehouse](docs/warehouse.md) · [Test incremental lake storage locally](docs/azure.md)

| Layer | Implementation | Evidence |
| --- | --- | --- |
| Ingestion | [Python and DuckDB](lake) verify ZIPs, quarantine invalid records and write monthly Zstd Parquet | [21,508,661 accepted and 946 flagged](reports/lake_quality.md) |
| Analytics | [dbt Core](warehouse) builds 21 SQL models, including an incremental station-hour fact, five dimensions and eight marts | [63 dbt tests and independent reconciliation](reports/warehouse.md) |
| Forecasting | [scikit-learn](boosted.py) uses historical counts available by forecast time | [September MAE fell from 7.74 to 5.28 departures per station-hour](reports/boosted.md) |

## From trip archives to station metrics

```mermaid
flowchart LR
    A[NYC trip histories] --> B[Bronze · ZIPs and checksums]
    B --> C[Silver · Partitioned Parquet]
    B --> Q[Quarantine]
    C --> D[Gold · DuckDB SQL]
    C --> E[dbt · Trip and station facts]
    E --> F[Analytics marts]
    D --> G[Reconciliation]
    E --> G
    A --> H[Forecast backtests]
    H --> I[Interactive replay]
```

Seven end-month archives supply six months of station activity from September 2025 through February 2026. March contributes 433 late-ending February trips. Five station IDs ranked in the top ten every month. Weekday departures peaked at 17:00 and weekend departures at 14:00.

[Lake architecture](docs/lake.md) · [Analytical SQL](sql/lake) · [Lake notebook](notebooks/station_activity.ipynb) · [Dimensional model](docs/warehouse.md#grain-and-dependencies) · [dbt lineage](docs/lineage.png) · [KPI definitions](docs/kpis.md) · [Storage benchmark](reports/lake_benchmark.md) · [Warehouse benchmark](reports/warehouse.md#build-measurements)

## Recovering a lake snapshot

[Milestone 7C](docs/azure.md) adds incremental file transfers and verified restores. A local Azurite Blob test uploaded 11 synthetic files and sent zero bytes on the repeat run. In a separate local test, a February 2026 snapshot restored 1,219,436 accepted trips and 600,136 station-hours. [Verification details](reports/azure-verification.md)

The [offline demo](docs/azure.md#reproduce-offline) needs no cloud account. Azurite emulates Blob Storage locally. Gen2 SDK calls were tested with mocks and Bicep templates were compiled locally. No Azure infrastructure was deployed.

**Next milestone · Local orchestration with Apache Airflow** (planned). The goal is to schedule the existing ingestion, validation and dbt steps on a local machine. Future milestones must run with free, open-source or already available local resources, without payment details, subscriptions or cloud credits.

## When two station IDs change the ranking

At E 17 St & Broadway, the original archives contain both `5980.10` and `5980.1`. They ranked first and second by absolute imbalance. Combining just these IDs would leave 443 more arrivals than departures and move the pair to **216th**.

![Net departures of +13,073 and −13,516 compared with a hypothetical combined −443](docs/identity.png)

The audit found 90 candidate pairs. Matching names and coordinates can hide relocations or ID reuse. The warehouse keeps each ID as text and flags candidates for registry review before anyone interprets the flows as evidence of a shortage. [Read the investigation](reports/identity.md)

## Run the demo

Use Python 3.12 on Linux or macOS. The fixture builds seven tiny synthetic partitions, compares corrected incremental results with a full refresh and generates browsable dbt documentation. Two deliberate data defects should trigger two test failures at the end. The script checks both and exits successfully when detected.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-browser.txt -r requirements-warehouse.txt
python warehouse/check_incremental.py
python -m unittest discover -s tests -v
python station_shortlist.py rank 2025-10-14T08 --budget 3
python -m http.server 8000 --directory dashboard
```

Open [the October replay](http://localhost:8000) or open `warehouse/target/static_index.html` locally for the fixture lineage. The replay uses bundled October predictions. [Full data setup](docs/lake.md) · [Warehouse and notebook commands](docs/warehouse.md) · [Browser tests](FORECASTING.md#regression-checks)

![October replay showing predicted and observed departures, uncertainty bands and station filters](docs/dashboard.png)

Across 740 matched hours, the three stations selected by the boosted model captured 89.6% of the departures available to a perfect hindsight shortlist. The weekly baseline captured 85.6%. [Station shortlist](reports/station_shortlist.md) · [Prediction intervals](reports/october_intervals.md) · [December holdout](reports/december_holdout.md) · [Forecasting methods and commands](FORECASTING.md)

Data supplied by Lyft Bikes and Scooters, LLC. This independent analysis uses the [official trip histories](https://citibikenyc.com/system-data) under the [data sharing policy](https://citibikenyc.com/data-sharing-policy).
