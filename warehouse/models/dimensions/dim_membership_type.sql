select distinct member_casual from {{ ref('stg_trips') }}
