# October forecast ranges for hourly Citi Bike departures

Two interval methods target **90% coverage** on the same 7,420 October 2025 station-hours. Coverage is the share of observed departure counts inside the forecast bounds, inclusive.

| Interval | Coverage | Mean width | Below range | Above range | Mean interval score |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pooled | 91.8% | 22.64 | 3.8% | 4.4% | 32.53 |
| Demand-scaled | 91.0% | 19.76 | 3.5% | 5.5% | 28.04 |

Widths and interval scores are in trips. The interval score adds a penalty for how far a missed count lies outside the range. Lower scores reflect narrower ranges, smaller misses, or both.

The frozen point model had an October MAE of 4.93 trips per station-hour. On the 7,400 rows that also had a weekly lag, the MAEs were 4.94 for boosting and 7.84 for the weekly lag.

## Coverage by time of day

Weekday commute windows are 07:00–10:00 and 16:00–19:00 New York time.

| Period | Station-hours | Pooled coverage | Pooled mean width | Scaled coverage | Scaled mean width |
| --- | ---: | ---: | ---: | ---: | ---: |
| Weekday AM commute | 690 | 87.5% | 26.21 | 85.2% | 25.92 |
| Weekday PM commute | 690 | 77.2% | 26.38 | 87.7% | 35.37 |
| Weekday outside commute | 4,120 | 95.5% | 21.62 | 93.2% | 16.58 |
| Weekend | 1,920 | 90.9% | 22.21 | 89.5% | 18.76 |

![Daily October coverage and mean width for the two interval methods.](october_intervals.png)

The scaled range covered 85.2% in its lowest-coverage time group (Weekday AM commute). At 7 Ave & Central Park South, its lowest-coverage station, coverage was 85.3%. Its lowest day was October 12, covering 80.8% of station-hours.

## Coverage by station

| Start station ID | Station | Pooled coverage | Scaled coverage |
| --- | --- | ---: | ---: |
| 6912.01 | 7 Ave & Central Park South | 89.1% | 85.3% |
| 5329.03 | West St & Chambers St | 88.8% | 88.5% |
| 6331.01 | W 31 St & 7 Ave | 92.3% | 89.8% |
| 6492.08 | 9 Ave & W 33 St | 92.3% | 91.6% |
| 6140.05 | W 21 St & 6 Ave | 91.4% | 91.8% |
| 6948.10 | Broadway & W 58 St | 91.5% | 91.9% |
| 6233.04 | Pier 61 at Chelsea Piers | 91.4% | 92.0% |
| 5905.12 | Broadway & E 14 St | 94.5% | 92.5% |
| 5788.13 | Lafayette St & E 8 St | 92.0% | 92.7% |
| 6726.01 | 11 Ave & W 41 St | 95.1% | 93.9% |

## Training, calibration, and test dates

The point model reused the winning gradient-boosting settings and fitted 36,700 April–August labels available by September 1. The two intervals used 7,192 September residuals whose station-hour counts were available by October 1. Model parameters and interval calibration stayed fixed for October. Available departure lags could update each hour.

The pooled method takes the split conformal order statistic of absolute errors. The scaled method divides errors by the square root of the point forecast, with a minimum scale of one. It takes the same finite-sample order statistic of the scaled errors and multiplies the radius back by the forecast's scale. The fitted pooled radius was 13.2447 trips and the scaled multiplier was 2.5865. Lower bounds are clipped at zero.

October kept the same ten stations and the source coverage rule. The rule excluded 2 of 744 October system hours. The November archive contributed 1,097 NYC October starts from trips ending in November. Excluded hour starts in New York time were 2025-10-20 03:00, 2025-10-20 04:00.

Time dependence and changing demand can shift coverage over time and across stations. The October values are empirical for one month. Live availability of the archived counts remains unverified.
