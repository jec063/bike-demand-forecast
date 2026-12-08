CREATE TEMP TABLE holdout_predictions AS
SELECT target.station_id, target.station_name, target.hour_local, target.hour_instant,
       target.departures AS actual, history.departures AS prediction,
       history.hour_local AS source_hour_local,
       history.count_available_at AS source_count_available_at,
       abs(target.departures - history.departures) AS absolute_error,
       date_part('isodow', target.hour_local) <= 5 AS weekday,
       date_part('hour', target.hour_local) AS hour_of_day
FROM hourly_departures AS target
LEFT JOIN hourly_departures AS history
    ON history.station_id = target.station_id
   AND history.hour_local = target.hour_local - INTERVAL '7 days'
   AND history.count_available_at <= target.hour_instant
WHERE target.hour_local >= $holdout_start::TIMESTAMP
  AND target.hour_local < $end_date::TIMESTAMP;
