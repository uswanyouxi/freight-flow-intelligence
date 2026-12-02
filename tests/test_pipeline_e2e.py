"""Synthetic integration test; requires a dedicated database ending in _test."""

import os
from pathlib import Path
from zipfile import ZipFile

import psycopg
import pytest

from freight.ml.train import read_faf_parquet
from freight.pipeline import freight_pipeline


def test_pipeline_end_to_end(tmp_path, monkeypatch):
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is required")

    with psycopg.connect(url) as conn:
        if not conn.info.dbname.endswith("_test"):
            pytest.fail("Refusing to run against a database not ending in _test")

    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.chdir(tmp_path)
    raw = Path("data/raw")
    raw.mkdir(parents=True)

    # Fabricated observations with hand-calculated expected results.
    with ZipFile(raw / "FAF6.0_State.zip", "w") as archive:
        archive.writestr(
            "FAF6.0_State.csv",
            "dms_origst,dms_destst,sctg2,dms_mode,trade_type,tons_2022,value_2022\n"
            "37,51,02,1,1,12,20\n"
            "37,51,02,2,1,4,10\n"
            "51,37,02,2,1,9,15\n"
            "37,37,02,1,1,30,40\n"
            "37,51,02,1,2,50,60\n",
        )

    with ZipFile(raw / "CF2200A01.zip", "w") as archive:
        archive.writestr(
            "CF2200A01.dat",
            "#GEOTYPE|ST|GEO_LABEL|DMODE|DMODE_LABEL|YEAR|TON|TON_F|VAL|VAL_F\n"
            "02|37|North Carolina|11|Truck|2022|10||0|S\n"
            "02|37|North Carolina|12|Rail|2022|0|S|15|\n"
            "16|37|Test area|11|Truck|2022|30||40|\n",
        )

    expected = {
        "fact_faf_flow": 3,
        "fact_cfs_state_mode": 2,
        "exported_faf_rows": 3,
    }
    assert freight_pipeline() == expected

    exported = read_faf_parquet(Path("artifacts/faf_mode_flows.parquet"))
    assert len(exported) == 3
    assert {row["sctg2"] for row in exported} == {"02"}
    assert all(isinstance(row["mode_code"], str) for row in exported)

    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT destination_fips, SUM(tonnage_thousand_tons)
                FROM analytics.faf_mode_flows
                WHERE origin_fips = '37'
                GROUP BY destination_fips
            """)
            assert cur.fetchall() == [("51", 16.0)]

            cur.execute("""
                SELECT mode_code,
                       100.0 * tonnage_thousand_tons
                       / SUM(tonnage_thousand_tons) OVER ()
                FROM analytics.faf_mode_flows
                WHERE origin_fips = '37'
                  AND destination_fips = '51' AND sctg2 = '02'
                ORDER BY mode_code
            """)
            assert cur.fetchall() == [("1", 75.0), ("2", 25.0)]

            cur.execute("""
                SELECT cfs_mode_code, tonnage_thousand_tons,
                       value_million_usd, tonnage_flag, value_flag
                FROM analytics.cfs_state_mode
                ORDER BY cfs_mode_code
            """)
            assert cur.fetchall() == [
                ("11", 10, None, None, "S"),
                ("12", None, 15, "S", None),
            ]

    # Repeat the same snapshot: database and export counts must stay unchanged.
    assert freight_pipeline() == expected
    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM warehouse.fact_faf_flow")
            assert cur.fetchone()[0] == 3
            cur.execute("SELECT COUNT(*) FROM warehouse.fact_cfs_state_mode")
            assert cur.fetchone()[0] == 2
    assert len(read_faf_parquet(Path("artifacts/faf_mode_flows.parquet"))) == 3


def test_failed_cfs_load_rolls_back_both_tables(tmp_path):
    import polars as pl
    from freight.warehouse import load_warehouse

    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is required")

    with psycopg.connect(url) as conn:
        if not conn.info.dbname.endswith("_test"):
            pytest.fail("Refusing to run against a database not ending in _test")

    processed = tmp_path / "processed"
    processed.mkdir()

    faf = pl.DataFrame({
        "year": [2022],
        "origin_fips": ["37"],
        "destination_fips": ["51"],
        "sctg2": ["02"],
        "mode_code": ["1"],
        "tonnage_thousand_tons": [12.0],
        "value_million_usd_2022": [20.0],
    })
    cfs = pl.DataFrame({
        "year": [2022],
        "origin_fips": ["37"],
        "origin_state_name": ["North Carolina"],
        "cfs_mode_code": ["11"],
        "cfs_mode_name": ["Truck"],
        "tonnage_thousand_tons": [10],
        "tonnage_flag": [""],
        "value_million_usd": [15],
        "value_flag": [""],
    })
    faf_path = processed / "faf_flows_2022.parquet"
    cfs_path = processed / "cfs_state_mode_2022.parquet"
    faf.write_parquet(faf_path)
    cfs.write_parquet(cfs_path)
    load_warehouse(url, processed)

    def snapshot():
        with psycopg.connect(url) as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT * FROM warehouse.fact_faf_flow
                    ORDER BY year, origin_fips, destination_fips, sctg2, mode_code
                """)
                faf_rows = cur.fetchall()
                cur.execute("""
                    SELECT * FROM warehouse.fact_cfs_state_mode
                    ORDER BY year, origin_fips, cfs_mode_code
                """)
                return faf_rows, cur.fetchall()

    before = snapshot()

    # FAF would change if the transaction were incorrectly committed.
    faf.with_columns(
        pl.lit(999.0).alias("tonnage_thousand_tons")
    ).write_parquet(faf_path)

    # Duplicate CFS business keys force failure after FAF has been loaded.
    pl.concat([cfs, cfs]).write_parquet(cfs_path)

    with pytest.raises(psycopg.errors.UniqueViolation):
        load_warehouse(url, processed)

    assert snapshot() == before
