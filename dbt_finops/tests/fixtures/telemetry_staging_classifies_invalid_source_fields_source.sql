SELECT
    CAST('2026-12-01' AS VARCHAR) AS "UsageDate",
    CAST('CoreApp' AS VARCHAR) AS "BusinessUnit",
    CAST('Free' AS VARCHAR) AS "UserTier",
    CAST(10 AS BIGINT) AS "ActiveUsers",
    CAST(20 AS BIGINT) AS "ApiCalls"
UNION ALL
SELECT
    CAST('not-a-date' AS VARCHAR) AS "UsageDate",
    CAST('DataPlatform' AS VARCHAR) AS "BusinessUnit",
    CAST('Standard' AS VARCHAR) AS "UserTier",
    CAST(10 AS BIGINT) AS "ActiveUsers",
    CAST(20 AS BIGINT) AS "ApiCalls"
UNION ALL
SELECT
    CAST('2026-12-03' AS VARCHAR) AS "UsageDate",
    CAST(NULL AS VARCHAR) AS "BusinessUnit",
    CAST('Free' AS VARCHAR) AS "UserTier",
    CAST(10 AS BIGINT) AS "ActiveUsers",
    CAST(20 AS BIGINT) AS "ApiCalls"
UNION ALL
SELECT
    CAST('2026-12-04' AS VARCHAR) AS "UsageDate",
    CAST('   ' AS VARCHAR) AS "BusinessUnit",
    CAST('Standard' AS VARCHAR) AS "UserTier",
    CAST(10 AS BIGINT) AS "ActiveUsers",
    CAST(20 AS BIGINT) AS "ApiCalls"
UNION ALL
SELECT
    CAST('2026-12-05' AS VARCHAR) AS "UsageDate",
    CAST('MLOps' AS VARCHAR) AS "BusinessUnit",
    CAST('Gold' AS VARCHAR) AS "UserTier",
    CAST(10 AS BIGINT) AS "ActiveUsers",
    CAST(20 AS BIGINT) AS "ApiCalls"
UNION ALL
SELECT
    CAST('2026-12-06' AS VARCHAR) AS "UsageDate",
    CAST('CoreApp' AS VARCHAR) AS "BusinessUnit",
    CAST('Free' AS VARCHAR) AS "UserTier",
    CAST(-1 AS BIGINT) AS "ActiveUsers",
    CAST(20 AS BIGINT) AS "ApiCalls"
UNION ALL
SELECT
    CAST('2026-12-07' AS VARCHAR) AS "UsageDate",
    CAST('CoreApp' AS VARCHAR) AS "BusinessUnit",
    CAST('Standard' AS VARCHAR) AS "UserTier",
    CAST(NULL AS BIGINT) AS "ActiveUsers",
    CAST(20 AS BIGINT) AS "ApiCalls"
UNION ALL
SELECT
    CAST('2026-12-08' AS VARCHAR) AS "UsageDate",
    CAST('MLOps' AS VARCHAR) AS "BusinessUnit",
    CAST('Premium' AS VARCHAR) AS "UserTier",
    CAST(10 AS BIGINT) AS "ActiveUsers",
    CAST(NULL AS BIGINT) AS "ApiCalls"
