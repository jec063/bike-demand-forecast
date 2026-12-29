-- Choose the station before evaluation. Every eligible hour has a positive system count.
WITH calendar AS (
    SELECT DISTINCT hour_local FROM targets
), panel AS (
    SELECT $station AS station_id, c.hour_local, coalesce(t.departures,0) AS actual,
           coalesce(t.available_local,c.hour_local + INTERVAL '1 hour') AS available_local
    FROM calendar c LEFT JOIN targets t ON c.hour_local=t.hour_local AND t.station_id=$station
)
SELECT p.*, h.actual AS weekly_lag
FROM panel p LEFT JOIN panel h
    ON h.hour_local=p.hour_local - INTERVAL '7 days' AND h.available_local<=p.hour_local
ORDER BY p.hour_local
