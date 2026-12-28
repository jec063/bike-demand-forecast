WITH totals AS (
    SELECT station_id,sum(departures)::BIGINT AS departures,sum(arrivals)::BIGINT AS arrivals,
           sum(members)::BIGINT AS members,max(departures) AS peak,
           stddev_pop(departures) AS active_hour_sd,
           sum(departures) FILTER (WHERE isodow(hour_local)>5)::BIGINT AS weekend
    FROM hourly GROUP BY 1
)
SELECT *,rank() OVER (ORDER BY departures DESC) AS demand_rank,
       rank() OVER (ORDER BY abs(departures-arrivals) DESC) AS imbalance_rank
FROM totals
