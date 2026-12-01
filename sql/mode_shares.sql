-- Example: 2022 North Carolina (37) to Virginia (51), commodity 01.
SELECT
    mode_code,
    tonnage_thousand_tons,
    ROUND(
        (100.0 * tonnage_thousand_tons
            / NULLIF(SUM(tonnage_thousand_tons) OVER (), 0))::numeric,
        2
    ) AS tonnage_share_pct
FROM analytics.faf_mode_flows
WHERE year = 2022
  AND origin_fips = '37'
  AND destination_fips = '51'
  AND sctg2 = '01'
ORDER BY tonnage_thousand_tons DESC, mode_code;
