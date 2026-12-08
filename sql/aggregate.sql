-- The archives supply New York wall-clock timestamps without an offset.
INSERT INTO system_bins
SELECT time_bucket(INTERVAL '5 minutes', started_at) AS bin_local, count(*)
FROM archive_rides
WHERE station_id IS NOT NULL
GROUP BY 1;

INSERT INTO departures_by_name
SELECT date_trunc('hour', started_at) AS hour_local, station_id, station_name,
       count(*) AS departures, max(ended_at) AS latest_ended_at
FROM archive_rides
WHERE station_id IS NOT NULL
GROUP BY 1, 2, 3;
