select
    date_trunc('month', started_at) as event_month, member_casual, count(*) as trips,
    count(start_station_id) as departures, count(distinct start_station_id) as stations,
    avg(duration_seconds) as mean_seconds, median(duration_seconds) as median_seconds,
    count(*) filter (where isodow(started_at) <= 5 and start_hour in (7, 8, 9, 16, 17, 18)) as commute_trips
from {{ ref('fct_trips') }} where {{ in_window('started_at') }}
group by 1, 2
