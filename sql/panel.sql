CREATE TEMP TABLE hourly_departures AS
WITH station_counts AS (
    SELECT d.hour_local, d.station_id, sum(d.departures)::BIGINT AS departures,
           max(d.latest_ended_at) AS latest_ended_at
    FROM departures_by_name AS d
    JOIN selected_stations USING (station_id)
    GROUP BY d.hour_local, d.station_id
)
SELECT s.station_id, s.station_name, c.hour_local,
       timezone('America/New_York', c.hour_local) AS hour_instant,
       coalesce(d.departures, 0) AS departures,
       greatest(
           timezone('America/New_York', c.hour_local) + INTERVAL '1 hour',
           timezone('America/New_York', d.latest_ended_at)
       ) AS count_available_at
FROM coverage AS c
CROSS JOIN selected_stations AS s
LEFT JOIN station_counts AS d
    ON d.hour_local = c.hour_local AND d.station_id = s.station_id
WHERE c.populated_bins = 12;
