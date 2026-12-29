select * from {{ ref('stg_audits') }} full join bike_checkpoint using (archive_month)
where stg_audits.checksum is distinct from bike_checkpoint.checksum
-- depends_on: {{ ref('fct_station_hourly') }}
