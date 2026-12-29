{{ config(materialized='table') }}
{% for role, ts in [('start','started_at'),('end','ended_at')] %}
    select
        {{ role }}_station_id as station_id, {{ role }}_station_name as label,
        '{{ role }}' as endpoint, date_trunc('month', {{ ts }}) as event_month,
        min({{ ts }}) as first_seen, max({{ ts }}) as last_seen, count(*) as observations,
        avg({{ role }}_lat) as latitude, avg({{ role }}_lng) as longitude
    from {{ ref('stg_trips') }}
    where {{ role }}_station_id is not null
    group by 1, 2, 4
    {% if not loop.last %}union all{% endif %}
{% endfor %}
