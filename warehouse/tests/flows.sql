with source_counts as (
    select
        count(start_station_id) filter (where {{ in_window('started_at') }}) as starts,
        count(end_station_id) filter (where {{ in_window('ended_at') }}) as ends,
        count(start_station_id) filter (where {{ in_window('started_at') }} and member_casual = 'member') as members
    from {{ ref('stg_trips') }}
), totals as (
    select sum(departures) as starts, sum(arrivals) as ends, sum(members) as members
    from {{ ref('fct_station_hourly') }}
)
select * from source_counts except select * from totals
