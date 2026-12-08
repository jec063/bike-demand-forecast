# Citi Bike weekly-lag baseline

The forecast is the observed departure count at the same station and local hour one week earlier. The target is the count of published trips starting during the hour, assigned by start station ID.

**Station selection** used April 1–August 31, 2025. **Holdout** covered September 1–30, 2025. All dates and hours are in America/New_York.

**September MAE was 7.74 trips per station-hour** across 7,200 scored forecasts out of 7,200 covered station-hours. Mean actual departures were 21.91 per covered station-hour.

## Error by station

| Start station ID | Station | Apr–Aug departures | September forecasts | MAE |
| --- | --- | ---: | ---: | ---: |
| 6140.05 | W 21 St & 6 Ave | 78,087 | 720 | 7.35 |
| 5329.03 | West St & Chambers St | 76,852 | 720 | 9.83 |
| 6233.04 | Pier 61 at Chelsea Piers | 76,269 | 720 | 6.93 |
| 5788.13 | Lafayette St & E 8 St | 70,165 | 720 | 6.78 |
| 6912.01 | 7 Ave & Central Park South | 65,674 | 720 | 10.98 |
| 6331.01 | W 31 St & 7 Ave | 65,256 | 720 | 7.09 |
| 6726.01 | 11 Ave & W 41 St | 64,907 | 720 | 6.13 |
| 6492.08 | 9 Ave & W 33 St | 64,726 | 720 | 7.31 |
| 5905.12 | Broadway & E 14 St | 63,854 | 720 | 6.23 |
| 6948.10 | Broadway & W 58 St | 63,697 | 720 | 8.79 |

## Weekday commute

AM covers hours starting 07:00–09:00. PM covers hours starting 16:00–18:00. Weekday means Monday through Friday, including holidays. Bias is prediction minus actual. All means are per station-hour.

| Period | Forecasts | Mean actual | MAE | Mean bias |
| --- | ---: | ---: | ---: | ---: |
| Weekday AM commute | 660 | 30.37 | 10.49 | -1.12 |
| Weekday PM commute | 660 | 56.86 | 15.74 | -1.07 |
| Weekday outside commute | 3,960 | 16.06 | 5.88 | -0.01 |
| Weekend | 1,920 | 19.06 | 7.89 | -0.53 |

![Line chart of September forecast MAE by local hour for weekdays and weekends, with weekday commute hours shaded.](baseline_mae.png)

Weekday error peaked in the 18:00 hour at 17.74 trips per station-hour. On September 8, the highest-error weekday commute date, the baseline averaged 23.5 predicted trips against 46.0 actual, with an MAE of 24.32. These forecasts used September 1, Labor Day, as their reference. The lower counts from that Monday carried forward into the following week.

## Source coverage

Every archive member passed the header and CRC checks. All retained ride IDs were unique across the archives. Archives group rows by trip end month. The October archive supplies September starts that ended in October. The table shows the archive audit alongside the coverage of each local start month.

An hour passes the coverage check when all twelve five-minute bins contain at least one NYC systemwide departure with a known start station ID.

| Archive | CSV parts | Retained starts | Starts in prior month | Verified hours | Empty 5-min bins | Fewest systemwide departures in an hour |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2025-04 | 4 | 3,724,495 | 0 | 720 / 720 | 0 | 119 |
| 2025-05 | 5 | 4,325,553 | 542 | 744 / 744 | 0 | 84 |
| 2025-06 | 5 | 4,759,345 | 886 | 719 / 720 | 1 | 236 |
| 2025-07 | 5 | 4,988,053 | 780 | 744 / 744 | 0 | 143 |
| 2025-08 | 6 | 5,121,533 | 290 | 744 / 744 | 0 | 167 |
| 2025-09 | 6 | 5,287,447 | 931 | 720 / 720 | 0 | 262 |
| 2025-10 | 5 | 639 | 639 | — | — | — |

The coverage check excluded the 2025-06-09 16:00 hour. Empty five-minute intervals start at 16:45 local time.

Of 28,207,065 retained starts, 12,304 lacked a start station ID and were excluded from station counts and the coverage check. This check detects blank time intervals in the exports. Individual station uptime and partial data loss within populated bins remain unverified.

The longest retained ride lasted 243.8 hours. The baseline uses a past count only after its hour has ended and all recorded rides departing in that station-hour have ended. This cutoff uses the timestamps in the export. Availability from an operational feed remains unverified.

## Next experiment

Compare a gradient-boosted model with this baseline using lagged counts, calendar features, and rolling validation in April–August. Use only features available at each hour's start, then score the frozen model on September.
