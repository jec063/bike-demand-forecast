select ride_id from {{ ref('fct_trips') }} t
left join {{ ref('dim_station') }} a on start_station_id = a.station_id
left join {{ ref('dim_station') }} b on end_station_id = b.station_id
left join {{ ref('dim_membership_type') }} m using (member_casual)
left join {{ ref('dim_rideable_type') }} r using (rideable_type)
left join {{ ref('dim_date') }} d on start_day = d.day
left join {{ ref('dim_date') }} e on end_day = e.day
where
    a.station_id is distinct from start_station_id or b.station_id is distinct from end_station_id
    or m.member_casual is null or r.rideable_type is null or d.day is null or e.day is null
