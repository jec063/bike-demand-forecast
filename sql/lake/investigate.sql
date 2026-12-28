WITH flows AS (
    SELECT station_id,sum(departures) AS departures,sum(arrivals) AS arrivals,
           stddev_pop(departures) AS active_hour_sd
    FROM activity GROUP BY 1
)
SELECT *,departures-arrivals AS net_out,
       rank() OVER (ORDER BY departures DESC) AS demand_rank,
       rank() OVER (ORDER BY abs(departures-arrivals) DESC) AS imbalance_rank,
       rank() OVER (ORDER BY active_hour_sd DESC) AS volatility_rank
FROM flows
QUALIFY least(demand_rank,imbalance_rank,volatility_rank)<=5
ORDER BY demand_rank,station_id
