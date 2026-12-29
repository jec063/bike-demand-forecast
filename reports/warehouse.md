# Citi Bike analytical warehouse · Milestone 7B

[Reproduction and schema](../docs/warehouse.md) · [KPI dictionary](../docs/kpis.md) · [Analysis](../notebooks/warehouse.ipynb) · [Lineage](../docs/lineage.png) · [Identity review](identity.md)

## Scope and reconciliation

The local branch feature/dbt-analytics-engineering descends from feature/data-lake-foundation at 500f252. Commit 6ebb8c3 adds the models and tests. Commit 581f70a adds independent checks and CI. The final documentation commit records these results. The stack uses Python 3.12, dbt Core 1.11.17, dbt-duckdb 1.10.1 and DuckDB 1.4.4. Two external sources feed **21 models** comprising two staging views, three intermediates, five dimensions, three facts and eight marts. The three facts use a trip view, incremental hourly table and rebuilt daily table.

The warehouse reads seven existing NYC end-month partitions covering September 2025 through March 2026. Its six analytical months end at midnight on March 1. The March archive captures February starts. The original 7A Gold files were used only as references. The dbt event union and conditional aggregation independently reproduced the prior full outer join.

| Check | Observed | Comparison with 7A |
| --- | ---: | --- |
| Archive rows from monthly manifests | 21,509,607 | Exact |
| Accepted records counted from Parquet | 21,508,661 | Exact |
| Rejected by subtraction | 946 | Exact |
| Distinct source station identifiers | 2,409 | Exact |
| Hourly keys, both flows, members and availability | 5,311,037 | Zero differing rows |
| Daily keys, both flows, members and net out | 381,482 | Zero differing rows |
| Weekday and weekend peak | 17:00 and 14:00 | Exact |
| Weekday and weekend member shares | 86.90% and 79.09% | Same at reported precision |
| 6140.05 departures | 71,561 | Exact |

The trip view retains 18,563,367 rides with either endpoint in the window. Of 18,562,436 starts, 10,247 lacked an origin ID. Station departures total 18,552,189 and identified arrivals total 18,505,927. Missing IDs, carryover and different endpoint clocks explain why these metrics use independent denominators. The [7A quality report](lake_quality.md) details the 946 exclusions. Daily rolling averages intentionally use cross-month history in dbt. Those averages were excluded from field parity.

## Five findings

1. Five station IDs ranked in the top ten every month. The monthly top ten captured 3.13% of known departures in September and 3.59% in February. The leading ID, 6140.05, had 71,561 starts.
2. Departures fell from 5.28 million in September to 1.22 million in February. Member share increased from 81.1% to 91.1% as absolute member starts fell. The largest adjacent-month station drop was 8,561 departures at 7141.07 in November, which had only two active days there. Review coverage and service records before inferring rider behaviour.
3. Weekday demand peaked three hours later than weekend demand. Weekday commute bands accounted for 35.7% of member trips and 24.9% of casual trips. Mean trip durations were 11.2 and 18.5 minutes respectively.
4. Station 5329.03 had the largest active-hour standard deviation, 20.21 departures. Station 6948.10 recorded more starts than ends in all six months, with 8,119 net departures. Extreme imbalances merit identifier checks before operational follow-up.
5. Ninety pairs of original identifiers differed by a trailing zero. Combining only the E 17 St pair hypothetically would move the first and second most imbalanced IDs to one ID ranked 216th. All pairs remain unresolved. [Pair evidence](station_candidates.csv)

## Build measurements

Linux x86-64 on AMD EPYC 9V74, two CPU equivalents, 8 GiB container, one dbt worker and two DuckDB threads. The isolated run used a fresh database, then invalidated the October checkpoint to exercise September and October replacement, then ran unchanged. All runs include CLI startup, 21 models and 63 tests. No source values changed during this timing experiment. A separate disposable fixture exercises actual data changes.

| Build | Elapsed seconds | Database bytes |
| --- | ---: | ---: |
| Full refresh | 38.705 | 90,976,256 |
| October invalidation | 40.410 | 148,123,648 |
| Unchanged | 31.185 | 146,288,640 |

The three builds agreed on distinct and total hourly keys, 18,552,189 starts, 18,505,927 ends, 15,755,793 member departures and the order-independent DuckDB row hash XOR 5591454049706024932. The largest child-process peak RSS was 1,472,792 KiB. File sizes reflect DuckDB allocation and reuse. An earlier run with competing test jobs took 70.512, 68.530 and 37.484 seconds. These timings show workload sensitivity. Changed partitions constrain writes, while the full test graph and other table builds still scan history. No reliable changed-build speedup was established.

### Equivalent total departure query

[Measurement code](../warehouse/reconcile.py) counted known origins with start dates inside the six months or summed equivalent stored departures. All returned 18,552,189. One warm-up per query, three timed executions in fixed order, shared OS cache retained. Elapsed times include fetching the scalar.

| Input | Milliseconds | Median ms |
| --- | --- | ---: |
| Direct Silver Parquet | 297.814, 274.795, 250.343 | 274.795 |
| Trip view | 669.918, 513.621, 592.776 | 592.776 |
| Incremental hourly table | 4.520, 4.492, 4.085 | 4.492 |
| Monthly table | 0.291, 0.277, 0.578 | 0.291 |

The trip view applies additional endpoint eligibility logic and avoids copying a wide table. The monthly table answers this aggregate with six rows. Its timing excludes construction and cannot be extrapolated to trip-level investigations.

## Verification and handoff

- Local genuine-data execution passed dbt debug, compile, build, 63 of 63 standalone tests, static docs generation, SQLFluff, the raw field audit and the executed notebook. Generated lineage was captured from dbt Docs.
- The synthetic seven-partition suite verified identical reruns, deletion, a September start arriving in October and an unidentified start. The corrected incremental result matched a fresh build on 13 unique hourly keys, six departures, seven arrivals and checksum 5260237633331473073. Both deliberate defects were caught by duplicate_rides and valid_hours.
- All 36 existing Python tests including the local Azurite fixture and five Chromium regressions passed. The ten-station snapshot still gives 740 matched hours, 89.6% boosted and 85.6% weekly capture. Forecast training, uncertainty and delayed-feed code stayed at the 7A revision. The historical fits were not rerun.
- The GitHub workflow now includes fixtures and lint. Hosted CI, genuine Azure services, macOS, live data availability and authoritative station identity remain unverified. No cloud deployment was performed.

The dimensional contracts and reconciled totals are ready for a 7C integration prototype. Before using them in scheduled reporting, establish source freshness monitoring, validate station crosswalks, test concurrent publication and benchmark larger refresh windows. The current implementation assumes a single writer and validated monthly inputs.

## How the reporting populations differ

Citi Bike groups these archives by the month a ride ends. Of 21,508,661 accepted rides, 931 began before September and 2,945,294 began in March. Removing both groups gives 18,562,436 starts in the six-month membership analysis. The trip fact also retains the 931 earlier starts for their in-window arrivals. Of 18,562,934 rides ending in the reporting window, 57,007 lacked a destination ID, leaving 18,505,927 station arrivals.

| Start month | Membership trips | Missing origin | Station departures | Ended next month, included in trips |
| --- | ---: | ---: | ---: | ---: |
| Sep 2025 | 5,287,099 | 2,117 | 5,284,982 | 639 |
| Oct 2025 | 4,732,219 | 3,143 | 4,729,076 | 1,097 |
| Nov 2025 | 3,415,471 | 1,344 | 3,414,127 | 137 |
| Dec 2025 | 2,091,663 | 1,190 | 2,090,473 | 266 |
| Jan 2026 | 1,816,286 | 1,336 | 1,814,950 | 171 |
| Feb 2026 | 1,219,698 | 1,117 | 1,218,581 | 433 |

Each monthly difference equals the count of starts without origin IDs. The final column is a subset of the first numeric column. Including March as a reporting month would require the next archive and a new validation window.

For the first six days of October through February, an independent station self-join averaged active days between each date and six days earlier. All 63,380 results agreed with the dbt range window within 0.00000001 trips. Of these, 60,747 differed from a window restarted on the first of each month.
