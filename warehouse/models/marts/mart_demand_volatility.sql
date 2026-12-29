select
    station_id, count(*) as active_hours, stddev_pop(departures) as hourly_sd,
    quantile_cont(departures, 0.95) as p95, max(departures) as peak
from {{ ref('fct_station_hourly') }} group by 1
