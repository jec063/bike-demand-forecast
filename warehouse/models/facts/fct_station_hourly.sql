-- depends_on: {{ ref('stg_audits') }}
{{ config(materialized='incremental', incremental_strategy='append',
          pre_hook="{{ remove_changed() }}",
          post_hook="create or replace table bike_checkpoint as select * from {{ ref('stg_audits') }}") }}

select
    station_id, hour_local,
    count(*) filter (where endpoint = 'start') as departures,
    count(*) filter (where endpoint = 'end') as arrivals,
    count(*) filter (where endpoint = 'start' and member_casual = 'member') as members,
    greatest(
        hour_local + interval '1 hour',
        max(ended_at) filter (where endpoint = 'start')
    ) as available_local
from {{ ref('int_events') }}
{% if is_incremental() %}
    where date_trunc('month', hour_local) in ({{ affected() }})
{% endif %}
group by station_id, hour_local
