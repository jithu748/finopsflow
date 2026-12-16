SELECT
    CAST('2026-12-01' AS DATE) AS "UsageDate",
    CAST('CoreApp' AS VARCHAR) AS "BusinessUnit",
    CAST('Premium' AS VARCHAR) AS "UserTier",
    CAST(10 AS BIGINT) AS "ActiveUsers",
    CAST('too-many' AS VARCHAR) AS "ApiCalls"
