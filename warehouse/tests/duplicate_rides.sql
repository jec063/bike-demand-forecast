select ('0x' || ride_id)::ubigint as id from {{ ref('stg_trips') }}
group by 1 having count(*) > 1
