with monthly as (
    select
        station_id, date_trunc('month', day) as event_month,
        sum(departures) as departures, sum(arrivals) as arrivals,
        avg(departures) as active_day_mean, max(departures) as peak_day
    from {{ ref('fct_station_daily') }} group by 1, 2
), ranked as (
    select
        *, rank() over (partition by event_month order by departures desc) as demand_rank,
        lag(event_month) over w as previous_month, lag(departures) over w as previous_trips,
        lead(event_month) over w as next_active_month
    from monthly window w as (partition by station_id order by event_month)
)
select
    *, case
        when previous_month + interval '1 month' = event_month
            then departures - previous_trips
    end as monthly_change
from ranked
