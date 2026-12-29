with totals as (
    select
        date_trunc('month', day) as event_month, sum(departures) as departures,
        sum(arrivals) as arrivals, sum(members) as members
    from {{ ref('fct_station_daily') }} group by 1
), segments as (
    select event_month, sum(departures) as starts from {{ ref('mart_membership_behaviour') }} group by 1
)
select * from totals t full join {{ ref('mart_monthly_demand') }} m using (event_month)
full join segments s using (event_month)
where
    t.departures is distinct from m.departures or t.arrivals is distinct from m.arrivals
    or t.members is distinct from m.members or t.departures is distinct from s.starts
