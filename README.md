# Citi Bike hourly departure forecasts

**At the start of an hour, how many Citi Bike trips will depart from each selected station during that hour?**

The prediction target is the number of observed trips with a given start station ID and a start time in the hour. The counts reflect the rides in Citi Bike’s published histories and omit rides the publisher filters out. Trips without a start station ID are excluded from station counts.

## Reproduce

Use Python 3.12 and allow approximately 8 GB of free disk space for the archives, one unpacked CSV at a time, dependencies and scratch files.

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

To download and verify the archives separately, run `python pipeline.py download`. The default cache is the sibling directory `../bike-data`, outside this Git checkout. Both commands accept `--raw-dir PATH`. The initial download is about 6.4 GB. To regenerate into a separate location, pass `--report-dir PATH` and, optionally, `--build-dir PATH`.

- [Baseline results and coverage checks](reports/baseline.md)
- `build/hourly_departures.parquet` contains station-hour targets for covered hours, with local wall time and a time-zone-aware instant.
- `build/holdout_predictions.parquet` contains September targets, lag values, lag timestamps and errors. A missing lag produces a null forecast and is excluded from MAE.
- `build/coverage.json` contains archive metadata, row counts, timestamp bounds and any hours excluded from the station panel.

## Source and coverage

This project uses Citi Bike's NYC ZIPs. The source manifest records the filename, exact size, CSV part count and SHA-256 for every verified archive. Each archive can be downloaded at `https://s3.amazonaws.com/tripdata/<file>`. The pipeline checks the archive, member sequence and CRC, exact CSV header, timestamp validity and uniqueness of all retained ride IDs. [Official trip histories](https://citibikenyc-marketing.lyft.net/system-data) · [Trip archive index](https://s3.amazonaws.com/tripdata/index.html) · [Source manifest](sources.json)

The archives group rides by **end** month, as verified by checking every end timestamp against its archive month. Counts, station selection and evaluation use the **start** timestamp. The October archive contributes September departures whose trips ended in October. March starts in the April archive and October starts in the October archive fall outside the analysis window. The requested start dates are unchanged.

CSV timestamps are interpreted as New York wall time. DuckDB groups departures into local clock hours and converts each hour boundary to its `America/New_York` instant. The analysis window has no daylight-saving transitions. An hour is eligible when all 12 five-minute intervals contain at least one departure with a known start station anywhere in the NYC files. The panel fills missing counts with zero only in eligible hours. The coverage check can detect empty intervals in the export. Station uptime, individual missing records and partial losses within populated intervals remain unverified.

## Station selection and evaluation

- **Selection** covers April 1 through August 31, 2025. Rank stations by total starts in covered hours, descending, with ties broken by ascending station ID. Select the first 10. IDs are strings. Display each station’s most common name in the selection window, with alphabetical tie-breaking.
- **Holdout** covers September 1 through September 30, 2025. At the start of each hour, predict the count observed at the same station and local clock hour seven days earlier. A lag is eligible only after its source hour ended and all its recorded rides ended. Earlier September observations can supply lags for later September forecasts. This retrospective evaluation assumes operational access to historical trip-start counts that are a week old. Operational feed availability remains unverified.
- **Scoring** weights station-hours equally. It reports overall MAE, station MAE and weekday AM (07:00–10:00) and PM (16:00–19:00) errors, with half-open windows. Weekdays are Monday through Friday and include holidays.

## Next experiment

Compare a gradient-boosted model using calendar features and observed lags. Tune it with rolling validation in April–August, then evaluate the frozen model against the same September protocol.
