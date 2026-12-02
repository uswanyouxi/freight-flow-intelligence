"""Dashboard rendering tests with fabricated query results and model files."""

import csv
import json
from pathlib import Path
from unittest.mock import MagicMock

import psycopg
import pytest
from streamlit.testing.v1 import AppTest


APP = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"


@pytest.fixture
def dashboard_env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DASHBOARD_DATABASE_URL", "unused-in-mocked-test")

    def rows_for(statement, params=()):
        if "SELECT DISTINCT origin_fips" in statement:
            return [{"origin_fips": "37"}, {"origin_fips": "51"}]
        if "SUM(tonnage_thousand_tons) AS total" in statement:
            return [{"destination_fips": "51", "total_thousand_tons": 16.0}]
        if "SELECT DISTINCT sctg2" in statement:
            return [{"sctg2": "02"}]
        if "tonnage_share_pct" in statement:
            return [
                {"mode_code": "1", "tonnage_thousand_tons": 12.0,
                 "tonnage_share_pct": 75.0},
                {"mode_code": "2", "tonnage_thousand_tons": 4.0,
                 "tonnage_share_pct": 25.0},
            ]
        if "FROM analytics.cfs_state_mode" in statement:
            return [{
                "origin_state_name": "Synthetic state",
                "cfs_mode_code": "11",
                "cfs_mode_name": "Truck",
                "tonnage_thousand_tons": 10,
                "tonnage_flag": None,
                "value_million_usd": None,
                "value_flag": "S",
            }]
        raise AssertionError(f"Unexpected query: {statement}")

    def connect(*args, **kwargs):
        conn = MagicMock()
        cursor = conn.__enter__.return_value.cursor.return_value.__enter__.return_value
        cursor.execute.side_effect = (
            lambda statement, params=(): setattr(
                cursor, "result_rows", rows_for(statement, params)
            )
        )
        cursor.fetchall.side_effect = lambda: cursor.result_rows
        return conn

    monkeypatch.setattr(psycopg, "connect", connect)
    return tmp_path


def write_model_files(root, prediction_run="test-run"):
    folder = root / "artifacts" / "ml"
    folder.mkdir(parents=True)
    metrics = {
        "run_id": "test-run",
        "data_kind": "synthetic",
        "schema_version": "0.1-draft",
        "counts": {"holdout_rows": 1},
        "models": {
            "majority_class": {
                "accuracy": 0.0, "macro_f1": 0.0, "balanced_accuracy": 0.0,
            }
        },
    }
    (folder / "metrics.json").write_text(json.dumps(metrics))
    records = {
        "confusion_matrix.csv": {
            "run_id": "test-run", "data_kind": "synthetic",
            "model": "majority_class", "true_mode_code": "2",
            "predicted_mode_code": "1", "count": 1,
        },
        "holdout_predictions.csv": {
            "run_id": prediction_run, "data_kind": "synthetic",
            "model": "majority_class", "year": "2022",
            "origin_fips": "37", "destination_fips": "51", "sctg2": "02",
            "true_mode_code": "2", "predicted_mode_code": "1",
        },
    }
    for filename, record in records.items():
        with (folder / filename).open("w", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=list(record))
            writer.writeheader()
            writer.writerow(record)


def test_data_sections_work_without_model_files(dashboard_env):
    app = AppTest.from_file(str(APP)).run(timeout=30)
    assert not app.exception
    assert not app.error
    assert [tab.label for tab in app.tabs] == [
        "FAF flows", "CFS statistics", "Model evaluation",
    ]
    assert any("Model results are not available" in item.value for item in app.info)
    assert len(app.dataframe) >= 3
    shares = app.dataframe[1].value
    assert shares["tonnage_share_pct"].tolist() == [75.0, 25.0]
    cfs = app.dataframe[2].value
    assert cfs["value_million_usd"].isna().all()
    assert cfs["value_flag"].tolist() == ["S"]


def test_model_results_render_and_error_filter_toggles(dashboard_env):
    write_model_files(dashboard_env)
    app = AppTest.from_file(str(APP)).run(timeout=30)
    assert not app.exception
    assert not app.error
    assert any("synthetic" in item.value for item in app.warning)
    assert app.checkbox[0].value is True
    app.checkbox[0].uncheck().run(timeout=30)
    assert not app.exception
    assert not app.error
    assert app.checkbox[0].value is False


def test_mixed_model_runs_show_error_without_crashing(dashboard_env):
    write_model_files(dashboard_env, prediction_run="different-run")
    app = AppTest.from_file(str(APP)).run(timeout=30)
    assert not app.exception
    assert any("Model files are invalid" in item.value for item in app.error)
    assert len(app.dataframe) >= 3
