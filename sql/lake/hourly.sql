WITH departures AS (
    SELECT start_station_id AS station_id, date_trunc('hour',started_at) AS hour_local,
           count(*) AS departures, countif(member_casual='member')::BIGINT AS members,
           max(ended_at) AS latest_end
    FROM trips WHERE started_at >= $first AND started_at < $stop AND start_station_id IS NOT NULL
    GROUP BY 1,2
), arrivals AS (
    SELECT end_station_id AS station_id, date_trunc('hour',ended_at) AS hour_local, count(*) AS arrivals
    FROM trips WHERE ended_at >= $first AND ended_at < $stop AND end_station_id IS NOT NULL
    GROUP BY 1,2
)
SELECT station_id,hour_local,coalesce(departures,0) AS departures,
       coalesce(arrivals,0) AS arrivals,coalesce(members,0) AS members,
       greatest(hour_local + INTERVAL '1 hour',latest_end) AS available_local
FROM departures FULL JOIN arrivals USING(station_id,hour_local)
