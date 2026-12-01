-- Example: top 10 destinations by tonnage from North Carolina (37).
SELECT
    destination_fips,
    SUM(tonnage_thousand_tons) AS total_thousand_tons
FROM analytics.faf_mode_flows
WHERE year = 2022
  AND origin_fips = '37'
GROUP BY destination_fips
ORDER BY total_thousand_tons DESC, destination_fips
LIMIT 10;