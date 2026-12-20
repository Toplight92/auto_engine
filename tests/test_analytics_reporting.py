import json

import pytest

from app.core.analytics.reporting import (
    build_analysis_report,
    export_analysis_report,
    export_records_csv,
)
from app.core.data_analysis_executor import AnalysisExecutionResult


def test_report_contains_metrics_but_not_source_or_transformed_rows():
    execution = AnalysisExecutionResult(
        success=True,
        results=[
            {
                "operation": "sql_query",
                "result": {
                    "rows": [{"region": "Lagos", "sales": 100}],
                    "row_count": 1,
                    "columns": ["region", "sales"],
                },
            },
            {
                "operation": "summary",
                "result": {
                    "mean": 100,
                    "count": 1,
                    "data": [{"region": "Lagos", "sales": 100}],
                },
            },
        ],
    )
    report = build_analysis_report(
        "Summarize sales",
        execution,
        source_row_count=1,
    )
    assert report["status"] == "completed"
    assert report["source_row_count"] == 1
    assert report["steps"][0]["result"]["row_count"] == 1
    assert report["steps"][1]["result"]["mean"] == 100
    assert "rows" not in report["steps"][0]["result"]
    assert "data" not in report["steps"][1]["result"]


def test_report_json_serializes_dates_and_rejects_unsupported_formats():
    execution = AnalysisExecutionResult(
        success=True,
        results=[{"operation": "summary", "result": {"when": __import__("datetime").date(2025, 1, 1)}}],
    )
    report = build_analysis_report("Date report", execution)
    payload = json.loads(export_analysis_report(report))
    assert payload["steps"][0]["result"]["when"] == "2025-01-01"
    with pytest.raises(ValueError, match="Supported"):
        export_analysis_report(report, format="csv")


def test_csv_export_protects_spreadsheet_formula_cells():
    payload = export_records_csv([
        {"name": "Lagos", "amount": 100},
        {"name": "=HYPERLINK(1)", "amount": -25},
    ])
    assert "'=HYPERLINK(1)" in payload
    assert "-25" in payload


def test_csv_export_rejects_non_tabular_input():
    with pytest.raises(ValueError):
        export_records_csv("not rows")
