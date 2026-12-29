select ride_id from {{ ref('stg_trips') }}
where
    started_at is null or ended_at is null or ended_at < started_at
    or duration_seconds is null or duration_seconds not between 0 and 604800
    or abs(duration_seconds - epoch(ended_at - started_at)) > 0.00001
    or start_station_id = '' or end_station_id = ''
