CREATE OR REPLACE TEMP TABLE model_features AS
WITH lags AS (
    SELECT target.station_id, target.hour_local,
           max(history.departures) FILTER (WHERE lag.hours = 1) AS lag_1h,
           max(history.departures) FILTER (WHERE lag.hours = 2) AS lag_2h,
           max(history.departures) FILTER (WHERE lag.hours = 3) AS lag_3h,
           max(history.departures) FILTER (WHERE lag.hours = 4) AS lag_4h,
           max(history.departures) FILTER (WHERE lag.hours = 24) AS lag_24h,
           max(history.departures) FILTER (WHERE lag.hours = 48) AS lag_48h,
           max(history.departures) FILTER (WHERE lag.hours = 168) AS lag_168h,
           max(history.departures) FILTER (WHERE lag.hours = 336) AS lag_336h
    FROM hourly_departures AS target
    CROSS JOIN (VALUES (1), (2), (3), (4), (24), (48), (168), (336)) AS lag(hours)
    LEFT JOIN hourly_departures AS history
        ON history.station_id = target.station_id
       AND history.hour_local = target.hour_local - lag.hours * INTERVAL '1 hour'
       AND history.count_available_at + $delay_hours::INTEGER * INTERVAL '1 hour'
           <= target.hour_instant
    GROUP BY target.station_id, target.hour_local
), holidays(holiday_date) AS (
    VALUES (DATE '2025-05-26'), (DATE '2025-06-19'), (DATE '2025-07-04'), (DATE '2025-09-01'),
           (DATE '2025-10-13'), (DATE '2025-11-11'), (DATE '2025-11-27'), (DATE '2025-12-25')
)
SELECT row_number() OVER (ORDER BY target.hour_local, target.station_id) AS row_id,
       target.station_id, target.hour_local, target.count_available_at,
       target.departures AS actual,
       dense_rank() OVER (ORDER BY target.station_id) - 1 AS station_code,
       date_part('hour', target.hour_local)::INT AS hour_of_day,
       date_part('isodow', target.hour_local)::INT AS day_of_week,
       holiday.holiday_date IS NOT NULL AS is_holiday,
       prior.holiday_date IS NOT NULL AS prior_week_holiday,
       lags.* EXCLUDE (station_id, hour_local)
FROM hourly_departures AS target
JOIN lags USING (station_id, hour_local)
LEFT JOIN holidays AS holiday ON holiday.holiday_date = target.hour_local::DATE
LEFT JOIN holidays AS prior ON prior.holiday_date = (target.hour_local - INTERVAL '7 days')::DATE;
