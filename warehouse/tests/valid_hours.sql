select station_id from {{ ref('fct_station_hourly') }}
where
    not ({{ in_window('hour_local') }}) or arrivals < 0 or departures < 0
    or members not between 0 and departures or available_local < hour_local + interval '1 hour'
