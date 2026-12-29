-- Sparse positive targets only. Match prior weeks by timestamp, never by row offset.
WITH bins AS (
    SELECT date_trunc('hour',started_at) AS hour_local
    FROM trips WHERE started_at >= $first AND started_at < $stop AND start_station_id IS NOT NULL
    GROUP BY 1 HAVING count(DISTINCT minute(started_at)//5)=12
)
SELECT station_id,hour_local,departures,available_local
FROM hourly JOIN bins USING(hour_local)
WHERE departures>0 AND
    epoch(timezone('America/New_York',hour_local::DATE + INTERVAL '1 day')
          -timezone('America/New_York',hour_local::DATE::TIMESTAMP))=86400
