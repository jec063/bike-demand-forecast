with hours as (
    select
        station_id, hour_local::date as day, sum(departures) as departures,
        sum(arrivals) as arrivals, sum(members) as members
    from {{ ref('fct_station_hourly') }} group by 1, 2
)
select * from hours h full join {{ ref('fct_station_daily') }} d using (station_id, day)
where
    h.departures is distinct from d.departures or h.arrivals is distinct from d.arrivals
    or h.members is distinct from d.members
