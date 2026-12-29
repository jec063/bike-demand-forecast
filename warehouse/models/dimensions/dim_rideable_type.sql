select distinct rideable_type from {{ ref('stg_trips') }}
