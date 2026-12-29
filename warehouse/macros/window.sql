{% macro in_window(ts) %}
    {{ ts }} >= date '2025-09-01' and {{ ts }} < date '2026-03-01'
{% endmacro %}

{% macro affected() %}
    with changed as (
        select archive_month from {{ ref('stg_audits') }}
        full join bike_checkpoint using (archive_month)
        where stg_audits.checksum is distinct from bike_checkpoint.checksum
    )
    select archive_month from changed
    union
    select archive_month - interval '1 month' from changed
{% endmacro %}

{% macro remove_changed() %}
    {% if is_incremental() %}
        delete from {{ this }} where date_trunc('month',hour_local) in ({{ affected() }})
    {% else %}
        select 1
    {% endif %}
{% endmacro %}

{% test grain(model, keys) %}
    select {{ keys }} from {{ model }} group by {{ keys }} having count(*) > 1
{% endtest %}
