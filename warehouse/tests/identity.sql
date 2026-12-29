select * from {{ ref('mart_identity_review') }}
where station_id = candidate or candidate <> rtrim(station_id, '0') or status not in ('unresolved', 'conflicting')
