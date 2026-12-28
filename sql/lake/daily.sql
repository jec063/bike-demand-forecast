WITH totals AS (
    SELECT station_id,hour_local::DATE AS day,sum(departures)::BIGINT AS departures,
           sum(arrivals)::BIGINT AS arrivals,sum(members)::BIGINT AS members
    FROM hourly GROUP BY 1,2
)
SELECT *,departures-arrivals AS net_out,
       avg(departures) OVER (PARTITION BY station_id ORDER BY day
           RANGE BETWEEN INTERVAL '6 days' PRECEDING AND CURRENT ROW) AS active_day_mean_7d
FROM totals
