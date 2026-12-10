# Training Citi Bike forecasts for delayed trip counts

The delay-trained booster sees several versions of the historical inputs during training. All three models score the same 7,420 October 2025 station-hours at each of the 5 tested delays.

With zero added delay, the delay-trained model scored **5.09 MAE** and the original scored **4.93**. At 6 hours, the respective MAEs were **5.57** and **6.70**.

| Added delay | Original booster | Delay-trained booster | Calendar only |
| --- | ---: | ---: | ---: |
| 0h | 4.93 | 5.09 | 5.83 |
| 1h | 5.46 | 5.24 | 5.83 |
| 2h | 6.11 | 5.37 | 5.83 |
| 3h | 6.52 | 5.49 | 5.83 |
| 6h | 6.70 | 5.57 | 5.83 |
| Equal weight across delays | 5.94 | 5.35 | 5.83 |

MAE is measured in trips per station-hour. The pooled result weights the tested delays equally. The frequency of each delay in a live feed is unknown.

The delay-trained booster had the lowest overall MAE at 4 of the 4 nonzero delays.

![October MAE by simulated delay for the three models.](october_delay_training.png)

## Results by time of day

The table compares the shortest and longest tested delays. Weekday commute windows are 07:00–10:00 and 16:00–19:00 in New York time.

| Delay | Period | Original booster | Delay-trained booster | Calendar only |
| --- | --- | ---: | ---: | ---: |
| 0h | Weekday AM commute | 6.78 | 6.87 | 7.00 |
| 0h | Weekday PM commute | 9.54 | 9.64 | 13.05 |
| 0h | Weekday outside commute | 3.80 | 3.92 | 4.39 |
| 0h | Weekend | 5.02 | 5.33 | 5.89 |
| 6h | Weekday AM commute | 8.78 | 7.03 | 7.00 |
| 6h | Weekday PM commute | 11.96 | 10.93 | 13.05 |
| 6h | Weekday outside commute | 4.99 | 4.27 | 4.39 |
| 6h | Weekend | 7.74 | 5.89 | 5.89 |

## Training and evaluation

All fits use the same 36,700 April–August station-hour targets available by September 1. The original booster sees zero added lag delay during training. The delay-trained booster sees each target once per delay, for 183,500 training examples. A count is withheld until its archived availability timestamp plus the simulated delay. The two boosters use the same feature set and tree settings. The calendar-only model uses station and calendar features.

The delay-trained model learns from the lag values and the patterns of missing lags. Model weights stay fixed across all October replays. October was used in the earlier latency study, so these results are retrospective and live performance remains unverified.
