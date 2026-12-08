CREATE TEMP TABLE selected_stations AS
WITH selection_rows AS (
    SELECT d.*
    FROM departures_by_name AS d
    JOIN coverage AS c USING (hour_local)
    WHERE d.hour_local >= $start_date::TIMESTAMP
      AND d.hour_local < $holdout_start::TIMESTAMP
      AND c.populated_bins = 12
), station_totals AS (
    SELECT station_id, sum(departures)::BIGINT AS selection_departures
    FROM selection_rows
    GROUP BY station_id
    ORDER BY selection_departures DESC, station_id
    LIMIT 10
), names AS (
    SELECT s.station_id, s.station_name
    FROM selection_rows AS s
    JOIN station_totals AS t USING (station_id)
    WHERE s.station_name IS NOT NULL
    GROUP BY s.station_id, s.station_name
    QUALIFY row_number() OVER (
        PARTITION BY s.station_id ORDER BY sum(s.departures) DESC, s.station_name
    ) = 1
)
SELECT t.station_id, coalesce(n.station_name, t.station_id) AS station_name,
       t.selection_departures
FROM station_totals AS t
LEFT JOIN names AS n USING (station_id);
