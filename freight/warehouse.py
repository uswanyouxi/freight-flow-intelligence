import os
from pathlib import Path

import polars as pl
import psycopg
from psycopg import sql

FAF_COLUMNS = (
    "year",
    "origin_fips",
    "destination_fips",
    "sctg2",
    "mode_code",
    "tonnage_thousand_tons",
    "value_million_usd_2022",
)

CFS_COLUMNS = (
    "year",
    "origin_fips",
    "origin_state_name",
    "cfs_mode_code",
    "cfs_mode_name",
    "tonnage_thousand_tons",
    "tonnage_flag",
    "value_million_usd",
    "value_flag",
)


def load_warehouse(
    database_url: str,
    processed_dir: Path = Path("data/processed"),
) -> dict[str, int]:
    """Load the 2022 FAF and CFS snapshots in one transaction."""
    faf = pl.read_parquet(
        processed_dir / "faf_flows_2022.parquet",
        columns=FAF_COLUMNS,
    )
    cfs = pl.read_parquet(
        processed_dir / "cfs_state_mode_2022.parquet",
        columns=CFS_COLUMNS,
    )

    for name, frame in (("FAF", faf), ("CFS", cfs)):
        if frame.get_column("year").unique().to_list() != [2022]:
            raise ValueError(f"{name} must contain rows from 2022 only.")

    states = (
        set(faf.get_column("origin_fips"))
        | set(faf.get_column("destination_fips"))
        | set(cfs.get_column("origin_fips"))
    )
    schema_path = Path(__file__).resolve().parents[1] / "sql" / "schema.sql"

    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(2022, 1)")
            cur.execute(schema_path.read_text(encoding="utf-8"))

            cur.executemany(
                "INSERT INTO warehouse.dim_state (state_fips) "
                "VALUES (%s) ON CONFLICT DO NOTHING",
                [(code,) for code in sorted(states)],
            )
            cur.executemany(
                "INSERT INTO warehouse.dim_commodity (sctg2) "
                "VALUES (%s) ON CONFLICT DO NOTHING",
                [(code,) for code in faf.get_column("sctg2").unique().sort()],
            )
            cur.executemany(
                "INSERT INTO warehouse.dim_faf_mode (mode_code) "
                "VALUES (%s) ON CONFLICT DO NOTHING",
                [(code,) for code in faf.get_column("mode_code").unique().sort()],
            )

            snapshots = (
                ("fact_faf_flow", FAF_COLUMNS, faf),
                ("fact_cfs_state_mode", CFS_COLUMNS, cfs),
            )
            for name, columns, frame in snapshots:
                table = sql.Identifier("warehouse", name)
                cur.execute(
                    sql.SQL("DELETE FROM {} WHERE year = %s").format(table),
                    (2022,),
                )
                copy_query = sql.SQL("COPY {} ({}) FROM STDIN").format(
                    table,
                    sql.SQL(", ").join(map(sql.Identifier, columns)),
                )
                with cur.copy(copy_query) as copy:
                    for row in frame.select(*columns).iter_rows():
                        copy.write_row(row)

    return {"fact_faf_flow": faf.height, "fact_cfs_state_mode": cfs.height}


if __name__ == "__main__":
    counts = load_warehouse(os.environ["DATABASE_URL"])
    for table, count in counts.items():
        print(f"warehouse.{table}: {count:,} rows loaded")
