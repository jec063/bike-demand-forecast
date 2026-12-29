select
    station_id, sum(departures) as departures, sum(arrivals) as arrivals,
    sum(departures - arrivals) as net_out, count(*) as active_months,
    count(*) filter (where departures > arrivals) as outbound_months,
    rank() over (order by abs(sum(departures - arrivals)) desc) as imbalance_rank
from {{ ref('mart_station_performance') }} group by 1
