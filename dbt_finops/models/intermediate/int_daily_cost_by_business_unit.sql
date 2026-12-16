{{ config(materialized='table') }}
select usage_date, business_unit, billing_currency,
       sum(effective_cost) filter (where charge_category = 'Usage' and effective_cost >= 0) as positive_usage_cost,
       sum(effective_cost) filter (where charge_category = 'Purchase') as purchase_cost,
       sum(effective_cost) filter (where charge_category = 'Tax') as tax_cost,
       sum(effective_cost) filter (where charge_category = 'Credit') as credit_cost,
       sum(effective_cost) filter (where charge_category = 'Adjustment') as adjustment_cost,
       sum(effective_cost) filter (where charge_category_class = 'Other') as other_category_cost,
       count(*) as source_record_count,
       count(*) filter (where charge_category in ('Credit', 'Adjustment')) as excluded_credit_adjustment_count
from {{ ref('stg_focus_costs') }}
where row_quality_status = 'eligible'
group by usage_date, business_unit, billing_currency
