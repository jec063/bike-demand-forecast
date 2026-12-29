WITH hours AS (
    SELECT hour_local,sum(departures) AS trips,sum(members) AS members
    FROM activity GROUP BY 1
)
SELECT isodow(hour_local)>5 AS weekend,hour(hour_local) AS clock_hour,
       count(*) AS observed_hours,avg(trips) AS mean_departures,
       sum(members)/nullif(sum(trips),0) AS member_share
FROM hours GROUP BY 1,2 ORDER BY 1,2
