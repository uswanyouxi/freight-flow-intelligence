from pathlib import Path
from zipfile import ZipFile

import polars as pl


def clean_faf(zip_path: str | Path) -> pl.DataFrame:
    """Read the FAF archive and return 2022 domestic interstate flows."""
    with ZipFile(zip_path) as archive:
        with archive.open("FAF6.0_State.csv") as csv_file:
            raw = pl.read_csv(
                csv_file,
                schema_overrides={
                    "dms_origst": pl.String,
                    "dms_destst": pl.String,
                    "sctg2": pl.String,
                    "dms_mode": pl.String,
                    "trade_type": pl.Int64,
                    "tons_2022": pl.Float64,
                    "value_2022": pl.Float64,
                },
            )

    return raw.filter(
        (pl.col("trade_type") == 1) & (pl.col("dms_origst") != pl.col("dms_destst"))
    ).select(
        pl.lit(2022).alias("year"),
        pl.col("dms_origst").alias("origin_fips"),
        pl.col("dms_destst").alias("destination_fips"),
        pl.col("sctg2"),
        pl.col("dms_mode").alias("mode_code"),
        pl.col("tons_2022").alias("tonnage_thousand_tons"),
        pl.col("value_2022").alias("value_million_usd_2022"),
    )


def clean_cfs(zip_path: str | Path) -> pl.DataFrame:
    """Read CFS GAS01 and return 2022 state-level origin statistics."""
    with ZipFile(zip_path) as archive:
        with archive.open("CF2200A01.dat") as data_file:
            raw = pl.read_csv(
                data_file,
                separator="|",
                infer_schema=False,
                columns=[
                    "#GEOTYPE",
                    "ST",
                    "GEO_LABEL",
                    "DMODE",
                    "DMODE_LABEL",
                    "YEAR",
                    "TON",
                    "TON_F",
                    "VAL",
                    "VAL_F",
                ],
            )

    return raw.filter((pl.col("#GEOTYPE") == "02") & (pl.col("YEAR") == "2022")).select(
        pl.col("YEAR").cast(pl.Int32).alias("year"),
        pl.col("ST").alias("origin_fips"),
        pl.col("GEO_LABEL").alias("origin_state_name"),
        pl.col("DMODE").alias("cfs_mode_code"),
        pl.col("DMODE_LABEL").alias("cfs_mode_name"),
        pl.when(pl.col("TON_F") == "S")
        .then(None)
        .otherwise(pl.col("TON"))
        .cast(pl.Int64)
        .alias("tonnage_thousand_tons"),
        pl.col("TON_F").alias("tonnage_flag"),
        pl.when(pl.col("VAL_F") == "S")
        .then(None)
        .otherwise(pl.col("VAL"))
        .cast(pl.Int64)
        .alias("value_million_usd"),
        pl.col("VAL_F").alias("value_flag"),
    )


def main() -> None:
    raw_dir = Path("data/raw")
    output_dir = Path("data/processed")

    faf = clean_faf(raw_dir / "FAF6.0_State.zip")
    cfs = clean_cfs(raw_dir / "CF2200A01.zip")

    faf_key = ["year", "origin_fips", "destination_fips", "sctg2", "mode_code"]
    duplicates = faf.group_by(faf_key).len().filter(pl.col("len") > 1)
    if duplicates.height:
        raise ValueError(
            f"FAF has {duplicates.height} duplicate business keys. "
            f"Examples:\n{duplicates.head(5)}"
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    outputs = [
        (faf, output_dir / "faf_flows_2022.parquet"),
        (cfs, output_dir / "cfs_state_mode_2022.parquet"),
    ]
    for frame, path in outputs:
        frame.write_parquet(path)
        print(f"{path}: {frame.height:,} rows, {frame.width} columns")


if __name__ == "__main__":
    main()
