CREATE TEMP TABLE coverage AS
WITH bins AS (
    SELECT bin_local, sum(departures) AS departures
    FROM system_bins
    GROUP BY bin_local
)
SELECT date_trunc('hour', grid.bin_local) AS hour_local,
       count(bins.bin_local) AS populated_bins,
       list(grid.bin_local ORDER BY grid.bin_local)
           FILTER (WHERE bins.bin_local IS NULL) AS empty_bins_local,
       coalesce(sum(bins.departures), 0)::BIGINT AS system_departures
FROM range($start_date::TIMESTAMP, $end_date::TIMESTAMP, INTERVAL '5 minutes') AS grid(bin_local)
LEFT JOIN bins USING (bin_local)
GROUP BY 1;
