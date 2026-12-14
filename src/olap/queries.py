"""Reusable DuckDB SQL for normalized FOCUS cost analytics."""

TOTAL_BILLED_BY_PROVIDER = """
SELECT Provider AS provider, BillingCurrency AS currency,
       count(*) AS record_count, sum(BilledCost) AS billed_cost
FROM normalized_costs
GROUP BY Provider, BillingCurrency
ORDER BY provider, currency
"""

TOTAL_EFFECTIVE_BY_PROVIDER = """
SELECT Provider AS provider, BillingCurrency AS currency,
       count(*) AS record_count, sum(EffectiveCost) AS effective_cost
FROM normalized_costs
GROUP BY Provider, BillingCurrency
ORDER BY provider, currency
"""

COST_BY_SERVICE = """
SELECT ServiceCategory AS service_category, ServiceName AS service_name,
       BillingCurrency AS currency, count(*) AS record_count,
       sum(BilledCost) AS billed_cost, sum(EffectiveCost) AS effective_cost
FROM normalized_costs
GROUP BY ServiceCategory, ServiceName, BillingCurrency
ORDER BY effective_cost DESC NULLS LAST, service_category, service_name, currency
"""

DAILY_SPENDING = """
SELECT CAST(timezone('UTC', ChargePeriodStart) AS DATE) AS usage_date,
       BillingCurrency AS currency, count(*) AS record_count,
       sum(BilledCost) AS billed_cost, sum(EffectiveCost) AS effective_cost
FROM normalized_costs
GROUP BY usage_date, BillingCurrency
ORDER BY usage_date, currency
"""

MONTHLY_SPENDING = """
SELECT CAST(date_trunc('month', timezone('UTC', ChargePeriodStart)) AS DATE) AS usage_month,
       BillingCurrency AS currency, count(*) AS record_count,
       sum(BilledCost) AS billed_cost, sum(EffectiveCost) AS effective_cost
FROM normalized_costs
GROUP BY usage_month, BillingCurrency
ORDER BY usage_month, currency
"""

TOP_10_SERVICES_BY_EFFECTIVE_COST = """
SELECT ServiceCategory AS service_category, ServiceName AS service_name,
       BillingCurrency AS currency, count(*) AS record_count,
       sum(EffectiveCost) AS effective_cost, sum(BilledCost) AS billed_cost
FROM normalized_costs
GROUP BY ServiceCategory, ServiceName, BillingCurrency
ORDER BY effective_cost DESC NULLS LAST, service_category, service_name, currency
LIMIT 10
"""

PROVIDER_SERVICE_BREAKDOWN = """
SELECT Provider AS provider, ServiceCategory AS service_category,
       ServiceName AS service_name, BillingCurrency AS currency,
       count(*) AS record_count, sum(BilledCost) AS billed_cost,
       sum(EffectiveCost) AS effective_cost
FROM normalized_costs
GROUP BY Provider, ServiceCategory, ServiceName, BillingCurrency
ORDER BY provider, effective_cost DESC NULLS LAST, service_category, service_name
"""

BILLED_VS_EFFECTIVE = """
SELECT Provider AS provider, BillingCurrency AS currency,
       count(*) AS record_count, sum(BilledCost) AS billed_cost,
       sum(EffectiveCost) AS effective_cost,
       sum(BilledCost) - sum(EffectiveCost) AS billed_minus_effective
FROM normalized_costs
GROUP BY Provider, BillingCurrency
ORDER BY provider, currency
"""

CURRENCY_SUMMARY = """
SELECT BillingCurrency AS currency, count(*) AS record_count,
       sum(BilledCost) AS billed_cost, sum(EffectiveCost) AS effective_cost
FROM normalized_costs
GROUP BY BillingCurrency
ORDER BY currency NULLS LAST
"""

DATA_QUALITY_SUMMARY = """
SELECT count(*) AS record_count,
       count(*) FILTER (WHERE Provider IS NULL OR trim(Provider) = '') AS null_provider_count,
       count(*) FILTER (WHERE ServiceName IS NULL OR trim(ServiceName) = '') AS null_service_count,
       count(*) FILTER (WHERE BillingCurrency IS NULL OR trim(BillingCurrency) = '') AS null_currency_count,
       count(*) FILTER (WHERE BilledCost IS NULL) AS null_billed_cost_count,
       count(*) FILTER (WHERE EffectiveCost IS NULL) AS null_effective_cost_count,
       count(*) FILTER (WHERE ChargePeriodStart IS NULL) AS null_charge_period_start_count,
       count(*) FILTER (WHERE ChargePeriodEnd IS NULL) AS null_charge_period_end_count,
       count(*) FILTER (WHERE ChargePeriodStart IS NOT NULL AND ChargePeriodEnd IS NOT NULL
                         AND ChargePeriodStart >= ChargePeriodEnd) AS invalid_charge_period_count,
       count(*) FILTER (WHERE BillingPeriodStart IS NOT NULL) AS billing_period_start_populated_count,
       count(*) FILTER (WHERE BillingPeriodEnd IS NOT NULL) AS billing_period_end_populated_count,
       count(*) FILTER (WHERE BilledCost < 0) AS negative_billed_cost_count,
       count(*) FILTER (WHERE EffectiveCost < 0) AS negative_effective_cost_count
FROM normalized_costs
"""

ANALYTIC_QUERIES = {
    "billed_by_provider": TOTAL_BILLED_BY_PROVIDER,
    "effective_by_provider": TOTAL_EFFECTIVE_BY_PROVIDER,
    "cost_by_service": COST_BY_SERVICE,
    "daily_spending": DAILY_SPENDING,
    "monthly_spending": MONTHLY_SPENDING,
    "top_10_services": TOP_10_SERVICES_BY_EFFECTIVE_COST,
    "provider_service_breakdown": PROVIDER_SERVICE_BREAKDOWN,
    "billed_vs_effective": BILLED_VS_EFFECTIVE,
    "currency_summary": CURRENCY_SUMMARY,
}
