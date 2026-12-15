"""Read-only DuckDB queries used by anomaly detection."""

from __future__ import annotations

BASE_GROUPS = ["Provider", "ServiceName", "BillingCurrency"]
OPTIONAL_GROUPS = {"account": "SubAccountId", "region": "RegionId"}


def daily_cost_sql(group_by: tuple[str, ...] = ()) -> str:
    groups = BASE_GROUPS + [OPTIONAL_GROUPS[item] for item in group_by]
    projection = ", ".join(f'"{name}" AS "{name}"' for name in groups)
    grouped = ", ".join(f'"{name}"' for name in groups)
    return f"""
SELECT {projection}, CAST(timezone('UTC', ChargePeriodStart) AS DATE) AS Date,
       ChargeCategory, count(*) AS InputRecordCount,
       count(EffectiveCost) AS CostRecordCount, sum(EffectiveCost) AS Cost
FROM normalized_costs
GROUP BY {grouped}, Date, ChargeCategory
ORDER BY {grouped}, Date, ChargeCategory
"""
