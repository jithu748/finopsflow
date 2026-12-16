{{ config(materialized='table') }}
with joined as (
    select
      coalesce(c.usage_date, t.usage_date) as usage_date,
      coalesce(c.business_unit, t.business_unit) as business_unit,
      c.billing_currency,
      c.positive_usage_cost,
      c.credit_cost,
      c.adjustment_cost,
      c.source_record_count,
      c.excluded_credit_adjustment_count,
      t.total_active_users,
      t.premium_active_users,
      t.api_calls,
      case when c.usage_date is null then 'telemetry_without_cost'
           when t.usage_date is null then 'cost_without_telemetry'
           else 'matched' end as match_status
    from {{ ref('int_daily_cost_by_business_unit') }} c
    full outer join {{ ref('int_daily_telemetry_by_business_unit') }} t
      on c.usage_date = t.usage_date and c.business_unit = t.business_unit
)
select usage_date, business_unit, billing_currency,
       positive_usage_cost, credit_cost, adjustment_cost,
       source_record_count, excluded_credit_adjustment_count,
       total_active_users, premium_active_users, api_calls, match_status,
       case when total_active_users > 0 then positive_usage_cost / total_active_users end as cost_per_active_user,
       case when premium_active_users > 0 then positive_usage_cost / premium_active_users end as cost_per_premium_user
from joined
