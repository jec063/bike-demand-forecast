with hours as (
    select hour_local, sum(departures) as departures, sum(members) as members
    from {{ ref('fct_station_hourly') }} group by 1
)
select
    weekend, clock_hour, count(*) as observed_hours, avg(departures) as mean_departures,
    sum(members) / nullif(sum(departures), 0) as member_share,
    dense_rank() over (partition by weekend order by avg(departures) desc) as peak_rank
from hours join {{ ref('dim_date') }} on day = hour_local::date
join {{ ref('dim_time') }} on clock_hour = hour(hour_local)
group by 1, 2
