-- Model the effect of merging one candidate pair at a time, holding every other ID fixed.
with original as (
    select
        r.*, a.imbalance_rank as original_rank, b.imbalance_rank as candidate_rank
    from mart_identity_review r
    left join mart_station_flow a using (station_id)
    left join mart_station_flow b on b.station_id = r.candidate
)
select
    o.*,
    case when combined_net is not null then 1 + (
        select count(*) from mart_station_flow f
        where f.station_id not in (o.station_id, o.candidate)
            and abs(f.net_out) > abs(o.combined_net)
    ) end as hypothetical_rank
from original o
order by least(original_rank, candidate_rank), station_id
