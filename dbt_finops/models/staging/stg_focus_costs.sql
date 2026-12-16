{{ config(materialized='view') }}

with parsed as (
    select
        try_cast(ChargePeriodStart as timestamptz) as charge_period_start_utc,
        try_cast(EffectiveCost as double) as effective_cost,
        try_cast(BillingCurrency as varchar) as billing_currency,
        try_cast(Provider as varchar) as provider,
        try_cast(ChargeCategory as varchar) as charge_category,
        try_cast(Tags as varchar) as tags,
        try_cast(Tags as json) as tags_json
    from {{ source('finops_inputs', 'focus_costs') }}
), classified as (
    select *,
        cast(timezone('UTC', charge_period_start_utc) as date) as usage_date,
        case
          when tags is null or trim(tags) = '' then 'missing_tags'
          when tags_json is null then 'malformed_tags'
          when json_type(tags_json) <> 'OBJECT' then 'non_object_tags'
          when json_type(tags_json, '$.BusinessUnit') is null then 'missing_business_unit'
          when json_type(tags_json, '$.BusinessUnit') <> 'VARCHAR' then 'invalid_business_unit_type'
          when nullif(trim(json_extract_string(tags_json, '$.BusinessUnit')), '') is null then 'missing_business_unit'
          else 'attributed'
        end as attribution_status,
        case
          when charge_category = 'Usage' then 'Usage'
          when charge_category = 'Purchase' then 'Purchase'
          when charge_category = 'Tax' then 'Tax'
          when charge_category = 'Credit' then 'Credit'
          when charge_category = 'Adjustment' then 'Adjustment'
          when charge_category is null or trim(charge_category) = '' then 'missing_charge_category'
          else 'Other'
        end as charge_category_class
    from parsed
), attributed as (
    select *,
       case when attribution_status = 'attributed'
            then nullif(trim(json_extract_string(tags_json, '$.BusinessUnit')), '') end as business_unit
    from classified
), quality as (
    select *,
       case
         when charge_period_start_utc is null then 'invalid_charge_period_start'
         when billing_currency is null or not regexp_full_match(trim(billing_currency), '[A-Z]{3}') then 'invalid_billing_currency'
         when effective_cost is null or not isfinite(effective_cost)
           or (effective_cost < 0 and coalesce(charge_category not in ('Credit', 'Adjustment'), true)) then 'invalid_effective_cost'
         when attribution_status <> 'attributed' then 'invalid_attribution'
         when charge_category_class = 'missing_charge_category' then 'invalid_charge_category'
         else 'eligible'
       end as row_quality_status
    from attributed
)
select charge_period_start_utc, usage_date, effective_cost, billing_currency, provider,
       charge_category, attribution_status, charge_category_class, business_unit,
       row_quality_status,
       case
         when row_quality_status = 'eligible' then 'valid_' || lower(charge_category_class)
         when charge_period_start_utc is null then 'invalid_charge_period_start'
         when billing_currency is null or not regexp_full_match(trim(billing_currency), '[A-Z]{3}') then 'invalid_billing_currency'
         when effective_cost is null or not isfinite(effective_cost)
           or (effective_cost < 0 and coalesce(charge_category not in ('Credit', 'Adjustment'), true)) then 'invalid_effective_cost'
         when attribution_status <> 'attributed' then attribution_status
         else 'invalid_charge_category'
       end as quality_classification,
       nullif(concat_ws('|',
         case when charge_period_start_utc is null then 'invalid_charge_period_start' end,
         case when billing_currency is null or not regexp_full_match(trim(billing_currency), '[A-Z]{3}') then 'invalid_billing_currency' end,
         case when effective_cost is null or not isfinite(effective_cost)
                    or (effective_cost < 0 and coalesce(charge_category not in ('Credit', 'Adjustment'), true)) then 'invalid_effective_cost' end,
         case when attribution_status <> 'attributed' then 'invalid_attribution:' || attribution_status end,
         case when charge_category_class = 'missing_charge_category' then 'invalid_charge_category' end
       ), '') as validation_flags
from quality
