{{ config(materialized='table') }}
with days as (
    select
        station_id, hour_local::date as day, sum(departures)::bigint as departures,
        sum(arrivals)::bigint as arrivals, sum(members)::bigint as members
    from {{ ref('fct_station_hourly') }} group by 1, 2
)
select
    *, departures - arrivals as net_out,
    avg(departures) over (
        partition by station_id order by day
        range between interval '6 days' preceding and current row
    ) as rolling_mean
from days
