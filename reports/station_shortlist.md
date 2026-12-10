# Which stations will have the most departures?

Suppose an analyst can review only three of the ten stations at the start of each hour. Rank stations by predicted departures and count the trips that subsequently started at those stations. The hindsight benchmark picks the three busiest stations using their observed counts.

The October 2025 replay has 740 matched hours. We excluded 2 hours with incomplete observations and 2 additional hours missing a weekly forecast. Every comparison uses the same ten candidates.

Capture divides total departures at shortlisted stations by the hindsight total for the same budget. Shortfall is the mean number of departures per hour by which the shortlist trails hindsight. Ties are broken by ascending station ID. Different selections with equal observed counts earn equal credit.

| Hours (New York time) | Stations selected | Hours scored | Boosted capture | Weekly capture | Boosted shortfall | Weekly shortfall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 1 | 740 | 85.0% | 80.6% | 4.96 | 6.42 |
| All | 3 | 740 | 89.6% | 85.6% | 8.69 | 12.07 |
| All | 5 | 740 | 92.6% | 89.4% | 9.28 | 13.18 |
| Weekday AM (07–10) | 3 | 69 | 89.9% | 89.3% | 10.78 | 11.42 |
| Weekday PM (16–19) | 3 | 69 | 94.5% | 91.3% | 11.88 | 18.61 |

The budgets represent hypothetical review capacity. These ten stations were selected using April–August data. The replay measures the ability to locate observed departures within that group. Estimating stockout risk or the benefit of rebalancing would also require bike inventories and arrivals.
