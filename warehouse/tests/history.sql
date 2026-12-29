select * from {{ ref('int_forecast_history') }}
where source_hour >= hour_local or available_local > hour_local
