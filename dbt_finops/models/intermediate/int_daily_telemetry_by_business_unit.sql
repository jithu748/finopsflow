{{ config(materialized='table') }}
select usage_date, business_unit,
       sum(active_users) as total_active_users,
       sum(active_users) filter (where user_tier = 'Premium') as premium_active_users,
       sum(api_calls) as api_calls,
       count(*) as telemetry_tier_rows
from {{ ref('stg_telemetry') }}
where row_quality_status = 'eligible'
group by usage_date, business_unit
