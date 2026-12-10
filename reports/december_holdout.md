# December 2025 holdout for delay-trained forecasts

**The December replay fell short of the combined claim.** The relative change in on-time MAE was **+15.10%**. Among the three prespecified delays (2h, 3h and 6h), the delay-trained booster improved at **2h, 3h, 6h**.

The claim requires lower MAE at each of 2h, 3h and 6h and an on-time MAE increase strictly below 5%. The comparison uses unrounded errors. The calendar-only model provides a reference.

| Added delay | Original booster | Delay-trained booster | Calendar only |
| --- | ---: | ---: | ---: |
| 0h | 3.94 | 4.54 | 10.46 |
| 1h | 5.69 | 5.15 | 10.46 |
| 2h | 7.57 | 5.75 | 10.46 |
| 3h | 8.51 | 6.31 | 10.46 |
| 6h | 8.87 | 6.54 | 10.46 |

MAE is in trips per station-hour. All models score the same 7,440 station-hours per delay.

## Weekday commute

AM covers 07:00–10:00 and PM covers 16:00–19:00 in New York time.

| Delay | Period | Station-hours | Original booster | Delay-trained booster | Calendar only |
| --- | --- | ---: | ---: | ---: | ---: |
| 0h | AM | 690 | 6.60 | 7.16 | 13.28 |
| 0h | PM | 690 | 8.12 | 8.48 | 26.11 |
| 1h | AM | 690 | 8.68 | 7.86 | 13.28 |
| 1h | PM | 690 | 11.80 | 9.62 | 26.11 |
| 2h | AM | 690 | 10.65 | 8.20 | 13.28 |
| 2h | PM | 690 | 15.66 | 11.19 | 26.11 |
| 3h | AM | 690 | 11.55 | 8.20 | 13.28 |
| 3h | PM | 690 | 17.53 | 13.54 | 26.11 |
| 6h | AM | 690 | 12.23 | 8.23 | 13.28 |
| 6h | PM | 690 | 18.01 | 14.54 | 26.11 |

## Data and frozen protocol

The three models use the original 36,700 eligible April–August targets and October experiment settings. The ten stations are unchanged. The holiday features include the known November and December federal holidays. December targets and errors were reserved for evaluation. Past trips can supply lag features once the source count has settled and the simulated delay has elapsed.

The November 2 clock-change day was dropped because archive timestamps lack offsets. The longest December lag looks back 14 days, so November 2 is outside the holdout's lag window.

The January archive supplied 266 December starts whose rides ended in January. The source coverage rule excluded 0 of 744 December hours.

Feed delays were simulated. Performance on a live feed remains unverified.
