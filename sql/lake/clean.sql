WITH typed AS (
    SELECT ride_id, rideable_type, try_cast(started_at AS TIMESTAMP) AS started_at,
           try_cast(ended_at AS TIMESTAMP) AS ended_at,
           start_station_name, nullif(trim(start_station_id),'') AS start_station_id,
           end_station_name, nullif(trim(end_station_id),'') AS end_station_id,
           try_cast(start_lat AS DOUBLE) AS start_lat, try_cast(start_lng AS DOUBLE) AS start_lng,
           try_cast(end_lat AS DOUBLE) AS end_lat, try_cast(end_lng AS DOUBLE) AS end_lng,
           member_casual, source_part, source_row,
           (start_lat IS NOT NULL AND try_cast(start_lat AS DOUBLE) IS NULL)
           OR (start_lng IS NOT NULL AND try_cast(start_lng AS DOUBLE) IS NULL)
           OR (end_lat IS NOT NULL AND try_cast(end_lat AS DOUBLE) IS NULL)
           OR (end_lng IS NOT NULL AND try_cast(end_lng AS DOUBLE) IS NULL) AS parse_error
    FROM raw_part
)
SELECT * EXCLUDE(parse_error), epoch(ended_at - started_at) AS duration_seconds,
       CASE
         WHEN ride_id IS NULL THEN 'missing_id'
         WHEN NOT regexp_full_match(ride_id,'[A-F0-9]{16}') THEN 'invalid_id'
         WHEN started_at IS NULL OR ended_at IS NULL OR NOT isfinite(started_at)
              OR NOT isfinite(ended_at) THEN 'timestamp'
         WHEN strftime(ended_at,'%Y-%m') <> $period THEN 'wrong_month'
         WHEN duration_seconds < 0 OR duration_seconds > 604800 THEN 'duration'
         WHEN member_casual IS NULL OR member_casual NOT IN ('member','casual')
           OR rideable_type IS NULL OR rideable_type NOT IN ('classic_bike','electric_bike','docked_bike')
           THEN 'category'
         WHEN NOT regexp_full_match(start_station_id,'[a-zA-Z0-9._-]+')
           OR NOT regexp_full_match(end_station_id,'[a-zA-Z0-9._-]+') THEN 'station'
         WHEN parse_error OR start_lat NOT BETWEEN -90 AND 90 OR end_lat NOT BETWEEN -90 AND 90
           OR start_lng NOT BETWEEN -180 AND 180 OR end_lng NOT BETWEEN -180 AND 180
           THEN 'coordinates'
       END AS failure
FROM typed
