# Gradient boosting for hourly Citi Bike departures

The model forecasts the published trip-start count at each of the same ten stations used in the weekly-lag benchmark. September 1–30, 2025 was held out from model fitting and parameter selection.

**September MAE was 5.28 for gradient boosting and 7.74 for the weekly lag** across 7,200 matched station-hours, a -31.8% change from the baseline. MAE is measured in trips per station-hour.

## Rolling validation

Each fold trained on an expanding window starting April 1 and scored the next month. Training labels had to be available at the fold cutoff. Validation labels had to be available by September 1. The candidate with the lowest pooled MAE across June, July and August was fitted once using 36,700 available labels before September 1. The winner used 63 maximum leaves per tree and 200 trees.

| Max leaves | Trees | June (7,190) | July (7,440) | August (7,430) | Pooled MAE |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 15 | 160 | 5.414 | 5.450 | 5.478 | 5.448 |
| 31 | 160 | 5.326 | 5.327 | 5.331 | 5.328 |
| 31 | 250 | 5.324 | 5.298 | 5.256 | 5.292 |
| 63 | 200 | 5.295 | 5.261 | 5.225 | 5.260 |

The station cohort was fixed using April–August trip starts, so these validation scores describe model selection for those stations. The September comparison uses the frozen cohort and model.

## Holdout error by station

| Start station ID | Station | Matched hours | Weekly-lag MAE | Boosted MAE |
| --- | --- | ---: | ---: | ---: |
| 5329.03 | West St & Chambers St | 720 | 9.83 | 6.70 |
| 5788.13 | Lafayette St & E 8 St | 720 | 6.78 | 5.00 |
| 5905.12 | Broadway & E 14 St | 720 | 6.23 | 4.69 |
| 6140.05 | W 21 St & 6 Ave | 720 | 7.35 | 5.75 |
| 6233.04 | Pier 61 at Chelsea Piers | 720 | 6.93 | 5.13 |
| 6331.01 | W 31 St & 7 Ave | 720 | 7.09 | 5.02 |
| 6492.08 | 9 Ave & W 33 St | 720 | 7.31 | 5.39 |
| 6726.01 | 11 Ave & W 41 St | 720 | 6.13 | 4.71 |
| 6912.01 | 7 Ave & Central Park South | 720 | 10.98 | 4.39 |
| 6948.10 | Broadway & W 58 St | 720 | 8.79 | 6.08 |

## Holdout error by time of day

Weekday commute windows are 07:00–10:00 and 16:00–19:00 New York time, including holidays that fall Monday through Friday.

| Period | Matched station-hours | Weekly-lag MAE | Boosted MAE |
| --- | ---: | ---: | ---: |
| Weekday AM commute | 660 | 10.49 | 7.40 |
| Weekday PM commute | 660 | 15.74 | 10.86 |
| Weekday outside commute | 3,960 | 5.88 | 4.06 |
| Weekend | 1,920 | 7.89 | 5.17 |

![September MAE at each local hour for weekly lag and gradient boosting, split by weekdays and weekends.](boosted_mae.png)

**Weekday PM commute** remained the model's hardest time group, with MAE 10.86 versus 15.74 for the weekly lag. The model's highest-error date was September 6, with an MAE of 7.48. The inputs capture recent counts and calendar patterns. Weather, events beyond the holiday calendar, and real-time bike inventory were outside this experiment.

## What was available at forecast time

The model uses station ID, local hour, day of week, federal holiday flags for the forecast day and one week earlier, and station lags of 1, 2, 3, 4, 24, 48, 168 and 336 hours. A lag is available after its source hour and all recorded rides in it have ended. Uncovered or unfinished lag hours are missing values for the trees. September observations can supply later September lag features as they become available. The model stays fixed throughout September.

The availability checks use archived timestamps. Live feed availability and station uptime remain unverified.
