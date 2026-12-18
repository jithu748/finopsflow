{{ config(materialized='view') }}

with parsed as (
    select
        try_cast(UsageDate as date) as usage_date,
        case when typeof(BusinessUnit) = 'VARCHAR' then nullif(trim(CAST(BusinessUnit AS VARCHAR)), '') end as business_unit,
        case when typeof(UserTier) = 'VARCHAR' then nullif(trim(UserTier), '') end as user_tier,
        typeof(BusinessUnit) = 'VARCHAR' as business_unit_is_string,
        typeof(ActiveUsers) in ('TINYINT', 'SMALLINT', 'INTEGER', 'BIGINT', 'HUGEINT', 'UTINYINT', 'USMALLINT', 'UINTEGER', 'UBIGINT') as active_users_is_integer,
        typeof(ApiCalls) in ('TINYINT', 'SMALLINT', 'INTEGER', 'BIGINT', 'HUGEINT', 'UTINYINT', 'USMALLINT', 'UINTEGER', 'UBIGINT') as api_calls_is_integer,
        try_cast(ActiveUsers as double) as active_users_numeric,
        try_cast(ApiCalls as double) as api_calls_numeric
    from {{ source('finops_inputs', 'daily_active_users') }}
), typed as (
    select *,
        case when active_users_is_integer and active_users_numeric is not null and isfinite(active_users_numeric)
                   and active_users_numeric >= 0 and floor(active_users_numeric) = active_users_numeric
             then try_cast(active_users_numeric as bigint) end as active_users,
        case when api_calls_is_integer and api_calls_numeric is not null and isfinite(api_calls_numeric)
                   and api_calls_numeric >= 0 and floor(api_calls_numeric) = api_calls_numeric
             then try_cast(api_calls_numeric as bigint) end as api_calls,
        count(*) over (partition by usage_date, business_unit, user_tier) as grain_row_count
    from parsed
)
select usage_date, business_unit, user_tier, active_users, api_calls,
       case
         when usage_date is null then 'invalid_usage_date'
         when business_unit is null or not business_unit_is_string then 'invalid_business_unit'
         when user_tier not in ('Free', 'Standard', 'Premium') or user_tier is null then 'invalid_user_tier'
         when active_users is null then 'invalid_active_users'
         when api_calls is null then 'invalid_api_calls'
         when grain_row_count > 1 then 'duplicate_telemetry_grain'
         else 'eligible'
       end as row_quality_status,
       case
         when usage_date is null then 'invalid_usage_date'
         when business_unit is null or not business_unit_is_string then 'invalid_business_unit'
         when user_tier not in ('Free', 'Standard', 'Premium') or user_tier is null then 'invalid_user_tier'
         when active_users is null then 'invalid_active_users'
         when api_calls is null then 'invalid_api_calls'
         when grain_row_count > 1 then 'duplicate_telemetry_grain'
         else 'valid_' || lower(user_tier)
       end as quality_classification,
       nullif(concat_ws('|',
         case when usage_date is null then 'invalid_usage_date' end,
         case when business_unit is null or not business_unit_is_string then 'invalid_business_unit' end,
         case when user_tier not in ('Free', 'Standard', 'Premium') or user_tier is null then 'invalid_user_tier' end,
         case when active_users is null then 'invalid_active_users' end,
         case when api_calls is null then 'invalid_api_calls' end,
         case when grain_row_count > 1 then 'duplicate_telemetry_grain' end
       ), '') as validation_flags
from typed
