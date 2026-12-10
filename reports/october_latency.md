# How late trip counts affect Citi Bike forecasts

An October 2025 replay compares the frozen boosted model under five added trip-count delays with a separately fitted calendar-only model. Every scenario scores the same 7,420 station-hours across the same ten stations.

The frozen model's MAE was **4.93 without an added delay** and **6.70 with 6 hours of added delay**. The calendar-only model scored **5.83 MAE** without using trip counts.

| Scenario | Overall MAE | Weekday AM | Weekday PM | Weekend | Any 1–4h lag | Mean lags available |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Frozen, +0h | 4.93 | 6.78 | 9.54 | 5.02 | 100.0% | 7.17 |
| Frozen, +1h | 5.46 | 7.43 | 10.14 | 5.76 | 99.5% | 6.18 |
| Frozen, +2h | 6.11 | 8.01 | 11.11 | 6.79 | 93.7% | 5.20 |
| Frozen, +3h | 6.52 | 8.46 | 11.74 | 7.43 | 28.0% | 4.27 |
| Frozen, +6h | 6.70 | 8.78 | 11.96 | 7.74 | 0.0% | 3.99 |
| Calendar only | 5.83 | 7.00 | 13.05 | 5.89 | 0.0% | 0.00 |

MAE is measured in trips per station-hour. Weekday AM covers 07:00–10:00 and weekday PM covers 16:00–19:00 in New York. Availability is computed at each forecast hour. The lag-based model has eight lag features.

![Forecast error and short-lag availability as simulated delay increases.](october_latency.png)

At the first tested delay where the calendar-only model did better overall (2 hours), MAE was 5.83 versus 6.11.

During weekday evening commutes, the frozen model still had lower MAE at 6 hours of delay (11.96 versus 13.05).

## What the replay simulates

A count first becomes eligible when its source hour and all recorded trips from that station-hour have ended. Each scenario adds a constant delay to that timestamp and hides any count that would still be pending when the forecast is issued. The underlying October target counts stay fixed.

Both models were fitted on the same 36,700 April–August labels available by September 1, using the existing boosted model's settings. The calendar-only model uses station ID, local hour, day of week, and holiday flags. The original model's fit stays fixed across delay scenarios. October was already used for the interval study, so this is a retrospective sensitivity analysis.

Actual trip-feed delays and performance with a model retrained for delayed data remain unverified.
