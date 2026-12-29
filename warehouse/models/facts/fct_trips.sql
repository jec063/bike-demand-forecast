select
    *, started_at::date as start_day, hour(started_at) as start_hour,
    ended_at::date as end_day, hour(ended_at) as end_hour
from {{ ref('stg_trips') }}
where {{ in_window('started_at') }} or {{ in_window('ended_at') }}
