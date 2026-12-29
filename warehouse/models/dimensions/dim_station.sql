with stats as (
    select
        station_id, min(first_seen) as first_seen, max(last_seen) as last_seen,
        count(distinct label) as names, sum(observations) as observations,
        avg(latitude) as latitude, avg(longitude) as longitude,
        max(latitude) - min(latitude) as lat_span, max(longitude) - min(longitude) as lng_span
    from {{ ref('int_station_evidence') }} group by 1
), labels as (
    select station_id, label from {{ ref('int_station_evidence') }}
    where label is not null group by 1, 2
    qualify row_number() over (partition by station_id order by sum(observations) desc, label) = 1
)
select * from stats left join labels using (station_id)
