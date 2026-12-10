# When does delay training pay off?

Suppose an operator must choose one model before knowing how fresh the trip counts will be. How often would counts have to arrive late for the delay-trained booster to have lower mean absolute error (MAE)?

Each row mixes on-time counts with one specified delay. The break-even share is the fraction of late station-hours at which the two models tie. Above each reported crossing, the delay-trained model wins. The last two columns show a worked example with 25% late counts. Negative differences favor delay training.

| Replay | Delay when late | Break-even late share | MAE difference at 25% late (trips/station-hour) | 95% block bootstrap range |
| --- | ---: | ---: | ---: | ---: |
| October | 1h | 42.2% | +0.066 | [+0.009, +0.110] |
| October | 2h | 18.0% | -0.064 | [-0.131, +0.005] |
| October | 3h | 13.6% | -0.137 | [-0.214, -0.059] |
| October | 6h | 12.5% | -0.161 | [-0.240, -0.082] |
| December | 1h | 52.0% | +0.309 | [+0.040, +0.672] |
| December | 2h | 24.7% | -0.008 | [-0.237, +0.304] |
| December | 3h | 21.3% | -0.103 | [-0.327, +0.200] |
| December | 6h | 20.4% | -0.136 | [-0.361, +0.170] |

## Reading the decision

A single late-feed rate is insufficient to choose a model. Longer delays can justify delay training at a lower frequency. Use the row matching the anticipated delay length and compare the threshold with the measured late-feed share. For a mix of delay lengths, weight each delay-specific MAE difference by its share and add the results.

## Method and scope

The calculation pairs both models on every covered station-hour in October (7,420 station-hours) and December (7,440 station-hours). For late share p, the expected error difference is (1 − p) × on-time difference + p × delayed difference. This assumes delays are equally likely at every evaluated station-hour. Concentration during peak hours or outages linked to demand would change the calculation.

The percentile ranges resample 5,000 sets of seven-day circular blocks within each month (seed 2025), truncating each draw to 31 days. All stations and delay scenarios for each sampled date stay together. Each replicate weights by covered station-hours. A range spanning zero leaves the model choice uncertain at 25% late. Each month contains only about four weeks, so treat these as sensitivity estimates. Actual feed latency frequencies and live performance remain unmeasured.
