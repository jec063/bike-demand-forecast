select
    ride_id, started_at, ended_at, start_station_id, end_station_id,
    start_station_name, end_station_name, start_lat, start_lng, end_lat, end_lng,
    rideable_type, member_casual, duration_seconds, source_part, source_row
from {{ source('silver', 'rides') }}
where ended_at >= date '2025-09-01' and ended_at < date '2026-04-01'
