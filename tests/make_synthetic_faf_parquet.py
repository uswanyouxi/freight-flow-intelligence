"""Generate synthetic-only multi-pair input for the baseline smoke test."""

import argparse
from pathlib import Path


def synthetic_rows():
    rows = []
    for left, right in (("01", "06"), ("37", "51"), ("36", "34"), ("12", "13"), ("04", "08")):
        for origin, destination in ((left, right), (right, left)):
            for commodity, winner in (("02", "01"), ("03", "02"), ("04", "01")):
                for mode in ("01", "02"):
                    rows.append(dict(year=2022, origin_fips=origin, destination_fips=destination,
                                     sctg2=commodity, mode_code=mode,
                                     tonnage_thousand_tons=12.0 if mode == winner else 4.0))
    # Exercise all exclusion audit reasons with additional synthetic state pairs.
    for origin, destination, modes in (
        ("09", "10", (("01", 5.0), ("02", 5.0))),
        ("16", "17", (("01", 0.0), ("02", 0.0))),
        ("18", "19", (("TEST_UNKNOWN", 9.0), ("01", 1.0))),
    ):
        for mode, tons in modes:
            rows.append(dict(year=2022, origin_fips=origin, destination_fips=destination,
                             sctg2="02", mode_code=mode, tonnage_thousand_tons=tons))
    return rows


def write_synthetic_parquet(path):
    import pyarrow as pa
    import pyarrow.parquet as pq

    table = pa.Table.from_pylist(synthetic_rows()).replace_schema_metadata({b"data_kind": b"synthetic"})
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("artifacts/synthetic/faf_mode_flows.parquet"))
    args = parser.parse_args()
    write_synthetic_parquet(args.output)
    print(f"Synthetic data written to {args.output}")
