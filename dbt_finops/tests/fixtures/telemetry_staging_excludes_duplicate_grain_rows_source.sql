SELECT
    CAST('2026-12-01' AS DATE) AS "UsageDate",
    CAST('CoreApp' AS VARCHAR) AS "BusinessUnit",
    CAST('Premium' AS VARCHAR) AS "UserTier",
    CAST(10 AS BIGINT) AS "ActiveUsers",
    CAST(50 AS BIGINT) AS "ApiCalls"
UNION ALL
SELECT
    CAST('2026-12-01' AS DATE) AS "UsageDate",
    CAST('CoreApp' AS VARCHAR) AS "BusinessUnit",
    CAST('Premium' AS VARCHAR) AS "UserTier",
    CAST(10 AS BIGINT) AS "ActiveUsers",
    CAST(50 AS BIGINT) AS "ApiCalls"
