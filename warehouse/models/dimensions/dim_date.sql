select d::date as day, isodow(d) > 5 as weekend, date_trunc('month', d) as event_month
from range(date '2025-08-25', date '2026-03-09', interval '1 day') as dates (d)
