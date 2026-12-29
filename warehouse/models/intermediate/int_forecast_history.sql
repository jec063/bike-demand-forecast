-- A count becomes usable only after the last observed ride finishes.
select t.station_id, t.hour_local, h.hour_local as source_hour, h.available_local, h.departures as weekly_count
from {{ ref('fct_station_hourly') }} t
join {{ ref('fct_station_hourly') }}
    h on t.station_id = h.station_id
and h.hour_local = t.hour_local - interval '7 days' and h.available_local <= t.hour_local
