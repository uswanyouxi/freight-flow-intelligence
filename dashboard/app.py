import csv
import hashlib
import json
import os
from pathlib import Path

import pandas as pd
import psycopg
from psycopg.rows import dict_row
import streamlit as st


st.set_page_config(page_title="Freight Flow Intelligence", layout="wide")
st.title("Freight Flow Intelligence")
st.caption("FAF: 2022 U.S. domestic interstate freight. CFS is shown separately.")


def query(statement, params=()):
    with psycopg.connect(
        os.environ["DASHBOARD_DATABASE_URL"], row_factory=dict_row
    ) as conn:
        with conn.cursor() as cur:
            cur.execute(statement, params)
            return pd.DataFrame(cur.fetchall())


try:
    states = query("""
        SELECT DISTINCT origin_fips
        FROM analytics.faf_mode_flows
        WHERE year = 2022
        ORDER BY origin_fips
    """)
except (psycopg.Error, KeyError):
    st.error("Cannot connect to the analytics database. Check configuration and run the pipeline.")
    st.stop()

if states.empty:
    st.info("No FAF data available. Run the pipeline first.")
    st.stop()

origin = st.sidebar.selectbox("Origin state FIPS", states["origin_fips"].tolist())
faf_tab, cfs_tab, ml_tab = st.tabs(["FAF flows", "CFS statistics", "Model evaluation"])

with faf_tab:
    st.subheader("Top destinations")
    destinations = query("""
        SELECT destination_fips,
               SUM(tonnage_thousand_tons) AS total_thousand_tons
        FROM analytics.faf_mode_flows
        WHERE year = 2022 AND origin_fips = %s
        GROUP BY destination_fips
        ORDER BY total_thousand_tons DESC, destination_fips
    """, (origin,))
    st.caption("Weight in thousand tons; all commodity groups and modes.")
    st.bar_chart(destinations.head(10).set_index("destination_fips"))
    st.dataframe(destinations.head(10), hide_index=True)

    st.subheader("Transportation mode shares")
    destination = st.selectbox(
        "Destination state FIPS", destinations["destination_fips"].tolist()
    )
    commodities = query("""
        SELECT DISTINCT sctg2 FROM analytics.faf_mode_flows
        WHERE year = 2022 AND origin_fips = %s AND destination_fips = %s
        ORDER BY sctg2
    """, (origin, destination))
    commodity = st.selectbox("Commodity SCTG2", commodities["sctg2"].tolist())
    shares = query("""
        SELECT mode_code, tonnage_thousand_tons,
               100.0 * tonnage_thousand_tons
               / NULLIF(SUM(tonnage_thousand_tons) OVER (), 0)
               AS tonnage_share_pct
        FROM analytics.faf_mode_flows
        WHERE year = 2022 AND origin_fips = %s
          AND destination_fips = %s AND sctg2 = %s
        ORDER BY tonnage_thousand_tons DESC, mode_code
    """, (origin, destination, commodity))
    st.caption("Share denominator: all modes for this directed state pair and commodity.")
    st.bar_chart(shares.set_index("mode_code")[["tonnage_share_pct"]])
    st.dataframe(shares, hide_index=True)

with cfs_tab:
    st.subheader("CFS origin-state transportation statistics")
    st.caption(
        "2022 CFS origin-state scope differs from FAF domestic interstate flows. "
        "Do not add the datasets or interpret them as equivalent totals. "
        "CFS mode categories may overlap; no mode shares are calculated here."
    )
    cfs = query("""
        SELECT origin_state_name, cfs_mode_code, cfs_mode_name,
               tonnage_thousand_tons, tonnage_flag,
               value_million_usd, value_flag
        FROM analytics.cfs_state_mode
        WHERE year = 2022 AND origin_fips = %s AND cfs_mode_code <> '00'
        ORDER BY tonnage_thousand_tons DESC NULLS LAST, cfs_mode_code
    """, (origin,))
    if cfs.empty:
        st.info("No CFS statistics for this origin.")
    else:
        st.write(cfs.iloc[0]["origin_state_name"])
        st.caption(
            "All modes total (00) excluded. Weight: thousand tons; value: million USD. "
            "S = suppressed (missing, not zero); Z = rounded to zero."
        )
        available = cfs.dropna(subset=["tonnage_thousand_tons"])
        st.bar_chart(
            available.set_index("cfs_mode_name")[["tonnage_thousand_tons"]]
        )
        st.dataframe(cfs, hide_index=True)

with ml_tab:
    st.subheader("Held-out model evaluation")
    folder = Path("artifacts/ml")
    paths = [folder / name for name in (
        "metrics.json", "confusion_matrix.csv", "holdout_predictions.csv"
    )]
    if not all(path.is_file() for path in paths):
        st.info("Model results are not available. Run the training command first.")
    else:
        try:
            metrics = json.loads(paths[0].read_text())
            with paths[1].open(newline="") as source:
                confusion = list(csv.DictReader(source))
            with paths[2].open(newline="") as source:
                predictions = list(csv.DictReader(source))

            for records in (confusion, predictions):
                if not records or any(
                    row["run_id"] != metrics["run_id"]
                    or row["data_kind"] != metrics["data_kind"]
                    for row in records
                ):
                    raise ValueError("Model files belong to different runs or are empty.")

            st.caption(
                f"Run: {metrics['run_id']} | Data: {metrics['data_kind']} | "
                f"Schema: {metrics['schema_version']}"
            )
            if metrics["data_kind"] != "official":
                st.warning("These results are synthetic and do not measure real freight performance.")

            input_path = Path("artifacts/faf_mode_flows.parquet")
            if input_path.is_file():
                current_hash = hashlib.sha256(input_path.read_bytes()).hexdigest()
                if current_hash != metrics["input_sha256"]:
                    st.warning("The input Parquet changed after training. Retrain before final reporting.")

            scores = pd.DataFrame([
                {
                    "model": name,
                    "accuracy": values["accuracy"],
                    "macro_f1": values["macro_f1"],
                    "balanced_accuracy": values["balanced_accuracy"],
                }
                for name, values in metrics["models"].items()
            ]).set_index("model")
            st.caption("Primary metric: Macro-F1. Holdout is grouped by undirected state pair.")
            st.dataframe(scores)
            st.bar_chart(scores[["macro_f1"]])
            st.write("Sample counts", metrics["counts"])

            model = st.selectbox("Model", list(metrics["models"]))
            matrix = pd.DataFrame([
                row for row in confusion if row["model"] == model
            ])
            matrix["count"] = pd.to_numeric(matrix["count"])
            matrix = matrix.pivot(
                index="true_mode_code", columns="predicted_mode_code", values="count"
            )
            st.write("Confusion matrix: rows = actual, columns = predicted")
            st.dataframe(matrix.style.background_gradient(cmap="Blues"))

            examples = pd.DataFrame([
                row for row in predictions if row["model"] == model
            ])
            if st.checkbox("Show errors only", value=True):
                examples = examples[
                    examples["true_mode_code"] != examples["predicted_mode_code"]
                ]
            st.write("Held-out prediction examples — first 100 matching rows")
            display_columns = [
                "origin_fips", "destination_fips", "sctg2",
                "true_mode_code", "predicted_mode_code",
                "dominant_mode_share",
            ]
            display_columns = [
                column for column in display_columns if column in examples.columns
            ]
            st.dataframe(
                examples[display_columns].head(100),
                hide_index=True,
            )
        except (ValueError, KeyError, OSError, TypeError):
            st.error("Model files are invalid or incompatible. Regenerate all three files together.")
