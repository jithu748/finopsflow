{{ config(materialized='table') }}

with cost_row_outcomes as (
    select
      'cost' as source_name,
      c.usage_date,
      c.business_unit,
      c.billing_currency,
      case
        when c.row_quality_status <> 'eligible' then 'excluded'
        when t.usage_date is null then 'unmatched_cost'
        else 'processed'
      end as primary_status,
      c.quality_classification,
      c.validation_flags,
      c.attribution_status,
      c.charge_category,
      cast(null as varchar) as user_tier,
      c.effective_cost as amount
    from {{ ref('stg_focus_costs') }} c
    left join {{ ref('int_daily_telemetry_by_business_unit') }} t
      on c.usage_date = t.usage_date and c.business_unit = t.business_unit
), telemetry_row_outcomes as (
    select
      'telemetry' as source_name,
      t.usage_date,
      t.business_unit,
      cast(null as varchar) as billing_currency,
      case
        when t.row_quality_status <> 'eligible' then 'excluded'
        when c.usage_date is null then 'unmatched_telemetry'
        else 'processed'
      end as primary_status,
      t.quality_classification,
      t.validation_flags,
      cast(null as varchar) as attribution_status,
      cast(null as varchar) as charge_category,
      t.user_tier,
      cast(null as double) as amount
    from {{ ref('stg_telemetry') }} t
    left join (
      select distinct usage_date, business_unit
      from {{ ref('int_daily_cost_by_business_unit') }}
    ) c on t.usage_date = c.usage_date and t.business_unit = c.business_unit
)
select source_name, usage_date, business_unit, billing_currency, primary_status,
       quality_classification, validation_flags, attribution_status, charge_category, user_tier,
       count(*) as record_count,
       sum(amount) as effective_cost_amount
from (
    select * from cost_row_outcomes
    union all
    select * from telemetry_row_outcomes
) outcomes
group by source_name, usage_date, business_unit, billing_currency, primary_status,
         quality_classification, validation_flags, attribution_status, charge_category, user_tier
