select
    (month || '-01')::date as archive_month, "rows" as source_rows,
    accepted, files."trips.parquet" as checksum
from {{ source('silver', 'audits') }}
where month between '2025-09' and '2026-03'
