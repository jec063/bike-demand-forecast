select station_id from {{ ref('fct_station_hourly') }}
anti join {{ ref('dim_station') }} using (station_id)
