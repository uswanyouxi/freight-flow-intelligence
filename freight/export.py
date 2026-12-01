import os
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl
import psycopg


def export_faf_mode_flows(
    database_url: str,
    output_path: Path = Path("artifacts/faf_mode_flows.parquet"),
) -> int:
    """Export the 2022 FAF analytics view and return the row count."""
    query = """
        SELECT
            year,
            origin_fips,
            destination_fips,
            sctg2,
            mode_code,
            tonnage_thousand_tons
        FROM analytics.faf_mode_flows
        WHERE year = 2022
    """

    with psycopg.connect(database_url) as conn:
        flows = pl.read_database(query, conn)

    if flows.is_empty():
        raise ValueError("No 2022 FAF flows found. Load the warehouse first.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_path.parent) as temp_dir:
        temp_path = Path(temp_dir) / output_path.name
        flows.write_parquet(temp_path)
        temp_path.replace(output_path)

    return flows.height


if __name__ == "__main__":
    row_count = export_faf_mode_flows(os.environ["DATABASE_URL"])
    print(f"artifacts/faf_mode_flows.parquet: {row_count:,} rows exported")
