{% for role, ts in [('start','started_at'), ('end','ended_at')] %}
    select
        {{ role }}_station_id as station_id, date_trunc('hour', {{ ts }}) as hour_local,
        '{{ role }}' as endpoint, member_casual, ended_at
    from {{ ref('fct_trips') }}
    where {{ in_window(ts) }} and {{ role }}_station_id is not null
    {% if not loop.last %}union all{% endif %}
{% endfor %}
