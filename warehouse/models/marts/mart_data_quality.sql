with observed as (
    select
        date_trunc('month', ended_at) as archive_month, count(*) as scanned,
        count(start_station_id) / count(*) as start_complete,
        count(end_station_id) / count(*) as end_complete
    from {{ ref('stg_trips') }} group by 1
)
select *, 1 - accepted / source_rows as quarantine_rate
from observed full join {{ ref('stg_audits') }} using (archive_month)
