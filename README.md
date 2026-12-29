# Citi Bike hourly departure forecasts

**At the start of an hour, how many Citi Bike trips will depart from each selected station during that hour?**

The prediction target is the number of observed trips with a given start station ID and a start time in the hour. The counts reflect the rides in Citi Bike’s published histories and omit rides the publisher filters out. Trips without a start station ID are excluded from station counts.

## Data lake and station analytics

[Build the local lake](docs/lake.md) · [Explore the executed notebook](notebooks/station_activity.ipynb) · [Review engineering results](reports/lake_engineering.md)

Seven monthly NYC archives supply 21.5 million trips for validation and six months of station activity. The DuckDB workflow writes monthly Parquet partitions, tracks rejected rows and supports snapshot transfers to local storage, Azure Blob or ADLS Gen2. The engineering report records verification by backend.

## dbt analytical warehouse

Python, DuckDB, dbt Core and SQLFluff support a warehouse with five dimensions, three facts and eight marts. The September–February analysis found five station IDs in the top ten every month. Two spellings of E 17 St & Broadway ranked first and second for absolute flow imbalance. A hypothetical merge would put the pair at rank 216.

```mermaid
flowchart LR
    A[Bronze ZIP] --> B[Silver Parquet]
    B --> C[Trip fact]
    C --> D[Hourly fact] --> E[Daily fact] --> F[BI marts]
    B --> G[Independent Gold reference]
    S[Station in two roles] --- C
    T[Date and time] --- C
    R[Membership and bike class] --- C
    S --- D
    S --- E
```

After the [lake setup](docs/lake.md), run the warehouse from the repository root with the environment active.

```sh
python -m pip install -r requirements-warehouse.txt
cd warehouse
dbt build
python reconcile.py
```

[Warehouse guide](docs/warehouse.md) · [Executed analysis](notebooks/warehouse.ipynb) · [KPI dictionary](docs/kpis.md) · [Results and limitations](reports/warehouse.md) · [dbt lineage](docs/lineage.png)

## Shortlist the busiest stations for an hour

Rank the ten selected stations by expected departures for a historical October hour. Choose how many stations to review with `--budget`. Both commands use the bundled snapshot and Python’s standard library.

```sh
python station_shortlist.py rank 2025-10-14T08 --budget 3
python station_shortlist.py report
```

Across 740 matched hours, the boosted top-three shortlist captured 89.6% of the departures a perfect hindsight shortlist could capture. The weekly lag captured 85.6%. The [station ranking report](reports/station_shortlist.md) compares budgets of one, three and five stations and breaks out weekday commute hours.

## Choosing a forecast model when feeds arrive late

The [feed-delay decision analysis](reports/delay_tradeoff.md) estimates how often counts must arrive late for delay training to reduce average forecast error. For two-hour delays, the break-even share was 18.0% in October and 24.7% in December. The analysis uses paired forecast errors and a weekly block bootstrap to show how much these decisions depend on the dates sampled.

To reproduce from the official trip archives after setup, run the following from the repository root. If both replay prediction files already exist in `build/`, only the last command is needed.

```sh
python pipeline.py delay-training
python pipeline.py december-holdout
python delay_tradeoff.py
```

## October forecast dashboard

Open the historical replay for any of the 10 stations and compare observed departures with the boosted forecast, weekly lag and either 90% interval. The dashboard includes a keyboard-operable chart, an hourly table, and coverage by commute period. The hourly table shows the whole-trip counts inside each forecast range.

From the repository root, serve the bundled October data with Python's standard library:

```sh
python -m http.server 8000 --directory dashboard
```

Open `http://localhost:8000` in your browser. To rebuild the bundled data from the raw archives, run the interval pipeline after the setup below, then run the export:

```sh
python pipeline.py intervals
python dashboard/build_data.py
```

## Reproduce

Use Python 3.12 and allow approximately 8 GB of free disk space for the baseline and boosted benchmarks, 9 GB for the October studies, or 10 GB for the December holdout. This includes the archives, one unpacked CSV at a time, dependencies and scratch files.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

From the repository root, this one command verifies or downloads the archives, runs the DuckDB pipeline and regenerates the report and plot.

```sh
python pipeline.py baseline
```

To rebuild the baseline and train, tune and evaluate the gradient-boosted model in one run:

```sh
python pipeline.py boosted
```

To calibrate prediction intervals on September and evaluate them on the October holdout:

```sh
python pipeline.py intervals
```

To replay October with simulated trip-feed delays and a calendar-only comparison:

```sh
python pipeline.py latency
```

The delay-training command compares a booster trained on simulated delays with the original models.

```sh
python pipeline.py delay-training
```

The December holdout tests the fixed delay-training claim on the next evaluation window.

```sh
python pipeline.py december-holdout
```

To download and verify the April–October source archives separately, run `python pipeline.py download`. The default cache is the sibling directory `../bike-data`, outside this Git checkout. All commands accept `--raw-dir PATH`. The initial download is about 6.4 GB. The October commands add the November archive, bringing the total to about 7.1 GB. The December command adds December and January archives, bringing the total to about 7.8 GB. To regenerate into a separate location, pass `--report-dir PATH` and, optionally, `--build-dir PATH`. Set `TMPDIR` to an existing scratch directory to place temporary CSVs and DuckDB spill files on a separate volume.

- [December holdout and claim decision](reports/december_holdout.md)
- [October delay-trained model comparison and plot](reports/october_delay_training.md)
- [October feed-delay results and plot](reports/october_latency.md)
- [October prediction interval results and plot](reports/october_intervals.md)
- [Gradient boosting versus the weekly lag](reports/boosted.md)
- [Baseline results and coverage checks](reports/baseline.md)
- `build/hourly_departures.parquet` contains station-hour targets for covered hours, with local wall time and a time-zone-aware instant.
- `build/holdout_predictions.parquet` contains September targets, lag values, lag timestamps and errors. A missing lag produces a null forecast and is excluded from MAE.
- `build/boosted_predictions.parquet` contains both September forecasts, actuals and absolute errors for comparison.
- `build/october_intervals.parquet` contains October actuals, point forecasts and both prediction intervals.
- `build/october_latency.parquet` contains October point forecasts and lag availability by delay scenario. A null delay identifies the calendar-only model.
- `build/october_delay_training.parquet` contains matched October predictions from the original, delay-trained, and calendar-only models.
- `build/december_holdout.parquet` contains the matched December forecasts at each delay.
- `build/coverage.json` contains archive metadata, row counts, timestamp bounds and any hours excluded from the station panel.

## Regression checks

GitHub Actions runs both suites on pull requests and pushes to `main`. [Verification workflow](.github/workflows/verify.yml)

With the model dependencies installed, the Python suite tests the pipeline and recomputes the published October dashboard metrics from the bundled snapshot. These checks run without the trip archive cache.

```sh
python -m unittest discover -s tests -v
```

The browser suite starts its own local server and exercises the dashboard in Chromium, including station and date selection, interval toggles, source gaps, and mobile layout.

```sh
python -m pip install -r requirements-browser.txt
python -m playwright install chromium
python -m unittest discover -s tests/browser -v
```

To use an existing system Chromium, set `PLAYWRIGHT_CHROMIUM_EXECUTABLE` to its executable path before running the browser suite.

## Source and coverage

This project uses Citi Bike's NYC ZIPs. The source manifest records the filename, exact size, CSV part count and SHA-256 for every verified archive. Each archive can be downloaded at `https://s3.amazonaws.com/tripdata/<file>`. The pipeline checks the archive, member sequence and CRC, exact CSV header, timestamp validity and uniqueness of all retained ride IDs. [Official trip histories](https://citibikenyc-marketing.lyft.net/system-data) · [Trip archive index](https://s3.amazonaws.com/tripdata/index.html) · [Source manifest](sources.json)

The archives group rides by **end** month, as verified by checking every end timestamp against its archive month. Counts, station selection and evaluation use the **start** timestamp. The October archive contributes September departures whose trips ended in October. March starts in the April archive and October starts in the October archive fall outside the analysis window. The baseline and boosted benchmarks still cover April–September starts. The interval study extends the panel through October and uses the November archive to recover October starts whose trips ended in November.

CSV timestamps are interpreted as New York wall time. DuckDB groups departures into local clock hours and converts each hour boundary to its `America/New_York` instant. The original benchmark ends before the fall clock change. The December study omits November 2, which falls outside the history used by December lags. An hour is eligible when all 12 five-minute intervals contain at least one departure with a known start station anywhere in the NYC files. The panel fills missing counts with zero only in eligible hours. The coverage check can detect empty intervals in the export. Station uptime, individual missing records and partial losses within populated intervals remain unverified.

## Station selection and evaluation

- **Selection** covers April 1 through August 31, 2025. Rank stations by total starts in covered hours, descending, with ties broken by ascending station ID. Select the first 10. IDs are strings. Display each station’s most common name in the selection window, with alphabetical tie-breaking.
- **Holdout** covers September 1 through September 30, 2025. At the start of each hour, predict the count observed at the same station and local clock hour seven days earlier. A lag is eligible only after its source hour ended and all its recorded rides ended. Earlier September observations can supply lags for later September forecasts. This retrospective evaluation assumes operational access to historical trip-start counts that are a week old. Operational feed availability remains unverified.
- **Scoring** weights station-hours equally. It reports overall MAE, station MAE and weekday AM (07:00–10:00) and PM (16:00–19:00) errors, with half-open windows. Weekdays are Monday through Friday and include holidays.

## Gradient boosting

The model uses station ID, local hour, day of week, federal holiday flags for the forecast day and the matching day a week earlier, and station counts lagged by 1, 2, 3, 4, 24, 48, 168 and 336 hours. A lag stays missing until its source hour and all its recorded rides have ended. The model supports missing values directly. [Federal holiday rules, 5 U.S.C. § 6103](https://www.law.cornell.edu/uscode/text/5/6103)

Four histogram gradient-boosting configurations compete on pooled MAE across expanding-window folds for June, July and August. Each fit uses labels available at its cutoff. Only validation labels available by September 1 contribute to tuning. The winner is refitted with the labels available before September, then held fixed for the September forecast evaluation. Both models are compared on the same station-hours, with breakdowns by station and commute period. [Gradient boosting results](reports/boosted.md)

## October prediction intervals

The October study freezes the earlier winning point model and calibrates two 90% split conformal ranges on September labels available by October 1. One range uses pooled absolute errors. The other scales the errors by the square root of the forecast, floored at a scale of one, to allow wider ranges when demand is high. October is a separate test of interval coverage, width and interval score at the same ten stations. [Interval comparison](reports/october_intervals.md)

## Trip-feed latency

The October sensitivity analysis adds 0, 1, 2, 3, or 6 hours to each historical count's archive-based availability timestamp before building lag features. One frozen boosted model scores the same October station-hours at each delay. A separately trained calendar-only model gives a reference for forecasting without trip counts. [Delay results](reports/october_latency.md)

## Training with delayed counts

This experiment replays the April–August training inputs at each of the five existing delay settings while preserving the same eligible labels. A single boosted model learns from the combined input rows. It uses the same feature columns and tree settings as the original booster. The October comparison uses the same station-hours and scenarios as the earlier latency study. [Model comparison](reports/october_delay_training.md)

## December holdout

The prespecified claim requires a lower overall MAE than the original booster at 2h, 3h and 6h of added delay and an on-time MAE increase below 5%. The claim is evaluated on December 2025 with the ten original stations, April–August training labels and October model settings. [December results](reports/december_holdout.md)
