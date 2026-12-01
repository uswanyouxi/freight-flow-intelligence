# Freight Warehouse ERD

```mermaid
erDiagram
    dim_state ||--o{ fact_faf_flow : "origin"
    dim_state ||--o{ fact_faf_flow : "destination"
    dim_state ||--o{ fact_cfs_state_mode : "origin"
    dim_commodity ||--o{ fact_faf_flow : "commodity"
    dim_faf_mode ||--o{ fact_faf_flow : "mode"

    dim_state {
        text state_fips PK
    }

    dim_commodity {
        text sctg2 PK
    }

    dim_faf_mode {
        text mode_code PK
    }

    fact_faf_flow {
        integer year PK
        text origin_fips PK,FK
        text destination_fips PK,FK
        text sctg2 PK,FK
        text mode_code PK,FK
        double tonnage_thousand_tons
        double value_million_usd_2022
    }

    fact_cfs_state_mode {
        integer year PK
        text origin_fips PK,FK
        text cfs_mode_code PK
        text origin_state_name
        text cfs_mode_name
        bigint tonnage_thousand_tons
        text tonnage_flag
        bigint value_million_usd
        text value_flag
    }
```

- **FAF grain:** One row per year, directed state pair, commodity, and FAF mode.
- **CFS grain:** One row per year, origin state, and CFS mode. CFS retains its own mode codes.
- **Analytics views:** `analytics.faf_mode_flows` exposes the six columns used in the ML export. `analytics.cfs_state_mode` exposes the CFS measures and their flags.