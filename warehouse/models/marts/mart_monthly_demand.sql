with monthly as (
    select
        event_month, sum(departures) as departures, sum(arrivals) as arrivals,
        sum(departures) filter (where demand_rank <= 10) / sum(departures) as top_ten_share
    from {{ ref('mart_station_performance') }} group by 1
), membership as (
    select date_trunc('month', day) as event_month, sum(members) as members
    from {{ ref('fct_station_daily') }} group by 1
)
select
    *, members / nullif(departures, 0) as member_share,
    sum(departures) over (order by event_month) as cumulative_departures
from monthly join membership using (event_month)
