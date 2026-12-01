CREATE SCHEMA IF NOT EXISTS warehouse;
CREATE SCHEMA IF NOT EXISTS analytics;

CREATE TABLE IF NOT EXISTS warehouse.dim_state (
    state_fips text PRIMARY KEY CHECK (state_fips ~ '^[0-9]{2}$')
);

CREATE TABLE IF NOT EXISTS warehouse.dim_commodity (
    sctg2 text PRIMARY KEY CHECK (sctg2 ~ '^[0-9]{2}$')
);

CREATE TABLE IF NOT EXISTS warehouse.dim_faf_mode (
    mode_code text PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS warehouse.fact_faf_flow (
    year integer NOT NULL,
    origin_fips text NOT NULL REFERENCES warehouse.dim_state (state_fips),
    destination_fips text NOT NULL REFERENCES warehouse.dim_state (state_fips),
    sctg2 text NOT NULL REFERENCES warehouse.dim_commodity (sctg2),
    mode_code text NOT NULL REFERENCES warehouse.dim_faf_mode (mode_code),
    tonnage_thousand_tons double precision NOT NULL
        CHECK (tonnage_thousand_tons >= 0),
    value_million_usd_2022 double precision,
    PRIMARY KEY (year, origin_fips, destination_fips, sctg2, mode_code),
    CHECK (origin_fips <> destination_fips)
);

CREATE TABLE IF NOT EXISTS warehouse.fact_cfs_state_mode (
    year integer NOT NULL,
    origin_fips text NOT NULL REFERENCES warehouse.dim_state (state_fips),
    origin_state_name text NOT NULL,
    cfs_mode_code text NOT NULL,
    cfs_mode_name text NOT NULL,
    tonnage_thousand_tons bigint,
    tonnage_flag text,
    value_million_usd bigint,
    value_flag text,
    PRIMARY KEY (year, origin_fips, cfs_mode_code)
);

CREATE OR REPLACE VIEW analytics.faf_mode_flows AS
SELECT
    year,
    origin_fips,
    destination_fips,
    sctg2,
    mode_code,
    tonnage_thousand_tons
FROM warehouse.fact_faf_flow;

CREATE OR REPLACE VIEW analytics.cfs_state_mode AS
SELECT
    year,
    origin_fips,
    origin_state_name,
    cfs_mode_code,
    cfs_mode_name,
    tonnage_thousand_tons,
    tonnage_flag,
    value_million_usd,
    value_flag
FROM warehouse.fact_cfs_state_mode;