with pairs as (
    select
        a.station_id, b.station_id as candidate, a.label, b.label as candidate_label,
        a.observations, b.observations as candidate_observations,
        a.names, b.names as candidate_names,
        greatest(a.first_seen, b.first_seen) as overlap_from,
        least(a.last_seen, b.last_seen) as overlap_until,
        sqrt(pow(111000 * (a.latitude - b.latitude), 2) + pow(84000 * (a.longitude - b.longitude), 2)) as metres
    from {{ ref('dim_station') }} a join {{ ref('dim_station') }} b
        on rtrim(a.station_id, '0') = b.station_id
    where regexp_full_match(a.station_id, '[0-9]+[.][0-9]+0')
)
select
    pairs.*, a.net_out, b.net_out as candidate_net,
    a.net_out + b.net_out as combined_net,
    case
        when label <> candidate_label or metres > 100 then 'conflicting'
        else 'unresolved'
    end as status
from pairs left join {{ ref('mart_station_flow') }} a using (station_id)
left join {{ ref('mart_station_flow') }} b on pairs.candidate = b.station_id
