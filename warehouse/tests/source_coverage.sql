select archive_month from {{ ref('mart_data_quality') }}
full join range(date '2025-09-01', date '2026-04-01', interval '1 month') d (expected)
    on archive_month = expected
where
    scanned is null or accepted is null or scanned <> accepted or source_rows < accepted
    or expected is null or checksum is null
