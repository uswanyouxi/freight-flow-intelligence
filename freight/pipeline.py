"""Orchestrate local freight snapshots through the warehouse and export."""

import os
from pathlib import Path
from time import perf_counter
from zipfile import ZipFile

from prefect import flow, get_run_logger, task

from freight.export import export_faf_mode_flows
from freight.transform import main as transform_snapshots
from freight.warehouse import load_warehouse


@task(name="validate-local-inputs")
def validate_inputs() -> None:
    logger = get_run_logger()
    inputs = {
        Path("data/raw/FAF6.0_State.zip"): "FAF6.0_State.csv",
        Path("data/raw/CF2200A01.zip"): "CF2200A01.dat",
    }
    for path, member in inputs.items():
        if not path.is_file():
            raise FileNotFoundError(f"Missing input: {path}")
        with ZipFile(path) as archive:
            if member not in archive.namelist():
                raise ValueError(f"{path} is missing {member}")
            bad_member = archive.testzip()
            if bad_member:
                raise ValueError(f"Corrupt ZIP member: {path}: {bad_member}")
        logger.info("Validated %s (%s bytes)", path, path.stat().st_size)


@task(name="clean-and-check-snapshots")
def clean_snapshots() -> None:
    started = perf_counter()
    transform_snapshots()
    get_run_logger().info(
        "Cleaning completed in %.2f seconds", perf_counter() - started
    )


@task(name="load-postgresql")
def load_snapshots() -> dict[str, int]:
    started = perf_counter()
    counts = load_warehouse(os.environ["DATABASE_URL"])
    get_run_logger().info(
        "Loaded rows: %s; elapsed %.2f seconds",
        counts,
        perf_counter() - started,
    )
    return counts


@task(name="export-model-parquet")
def export_model_input() -> int:
    started = perf_counter()
    count = export_faf_mode_flows(os.environ["DATABASE_URL"])
    get_run_logger().info(
        "Exported %s rows; elapsed %.2f seconds",
        count,
        perf_counter() - started,
    )
    return count


@flow(name="freight-local-snapshot-pipeline", log_prints=True)
def freight_pipeline() -> dict[str, int]:
    if not os.environ.get("DATABASE_URL"):
        raise ValueError("Set DATABASE_URL before running the pipeline.")

    validate_inputs()
    clean_snapshots()
    counts = load_snapshots()
    exported = export_model_input()

    if exported != counts["fact_faf_flow"]:
        raise ValueError("Export row count does not match loaded FAF row count.")

    get_run_logger().info("Pipeline completed; export row count matches warehouse.")
    return {**counts, "exported_faf_rows": exported}


if __name__ == "__main__":
    freight_pipeline()
