-- Example: 2022 CFS transportation modes for shipments originating in Alabama.
SELECT
    origin_state_name,
    cfs_mode_code,
    cfs_mode_name,
    tonnage_thousand_tons,
    tonnage_flag,
    value_million_usd,
    value_flag
FROM analytics.cfs_state_mode
WHERE year = 2022
  AND origin_fips = '01'
  AND cfs_mode_code <> '00'
ORDER BY tonnage_thousand_tons DESC NULLS LAST, cfs_mode_code;