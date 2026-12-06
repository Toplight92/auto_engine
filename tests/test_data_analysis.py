import pytest

from app.tools.implementations.data_analysis import execute_data_analysis


DATA = [
    {"region": "Lagos", "sales": 100},
    {"region": "Lagos", "sales": 150},
    {"region": "Abuja", "sales": 80},
    {"region": "Abuja", "sales": 120},
    {"region": "Port Harcourt", "sales": 200},
]


def test_summary():
    result = execute_data_analysis(
        operation="summary",
        data=DATA,
        field="sales",
    )

    assert result["success"] is True
    assert result["count"] == 5
    assert result["minimum"] == 80
    assert result["maximum"] == 200
    assert result["mean"] == 130


def test_group():
    result = execute_data_analysis(
        operation="group",
        data=DATA,
        group_by="region",
        value_field="sales",
    )

    assert result["success"] is True
    assert result["groups"]["Lagos"]["total"] == 250
    assert result["groups"]["Lagos"]["count"] == 2
    assert result["groups"]["Abuja"]["average"] == 100


def test_filter():
    result = execute_data_analysis(
        operation="filter",
        data=DATA,
        field="region",
        value="Lagos",
    )

    assert result["success"] is True
    assert result["count"] == 2


def test_trend():
    result = execute_data_analysis(
        operation="trend",
        data=[
            {"sales": 100},
            {"sales": 125},
            {"sales": 160},
        ],
        field="sales",
    )

    assert result["direction"] == "increasing"
    assert result["change"] == 60


def test_kpi():
    result = execute_data_analysis(
        operation="kpi",
        data=[],
        numerator=25,
        denominator=100,
    )

    assert result["rate"] == 0.25
    assert result["percentage"] == 25


def test_outliers():
    result = execute_data_analysis(
        operation="outliers",
        data=[
            {"sales": 10},
            {"sales": 11},
            {"sales": 10},
            {"sales": 12},
            {"sales": 100},
        ],
        field="sales",
        threshold=1.5,
    )

    assert result["success"] is True
    assert 100.0 in result["outliers"]


def test_invalid_operation():
    with pytest.raises(ValueError):
        execute_data_analysis(
            operation="unknown",
            data=DATA,
        )


def test_invalid_data():
    with pytest.raises(ValueError):
        execute_data_analysis(
            operation="summary",
            data="not-a-dataset",
            field="sales",
        )


def test_missing_numeric_values():
    with pytest.raises(ValueError):
        execute_data_analysis(
            operation="summary",
            data=[
                {"sales": "100"},
                {"sales": None},
            ],
            field="sales",
        )


def test_kpi_zero_denominator():
    with pytest.raises(ValueError):
        execute_data_analysis(
            operation="kpi",
            data=[],
            numerator=10,
            denominator=0,
        )


def test_profile():
    result = execute_data_analysis(
        operation="profile",
        data=[
            {"region": "Lagos", "sales": 100},
            {"region": "Lagos", "sales": 150},
            {"region": "Abuja", "sales": None},
        ],
    )

    assert result["success"] is True
    assert result["row_count"] == 3
    assert result["column_count"] == 2

    assert result["columns"]["sales"]["data_type"] == "numeric"
    assert result["columns"]["sales"]["missing"] == 1
    assert result["columns"]["sales"]["unique_values"] == 2

    assert result["columns"]["region"]["data_type"] == "categorical"
    assert result["columns"]["region"]["unique_values"] == 2


def test_profile_empty_dataset():
    result = execute_data_analysis(
        operation="profile",
        data=[],
    )

    assert result["success"] is True
    assert result["row_count"] == 0
    assert result["columns"] == {}


def test_quality():
    result = execute_data_analysis(
        operation="quality",
        data=[
            {"name": "A", "sales": 100},
            {"name": "B", "sales": None},
            {"name": "B", "sales": None},
            {"name": "C", "sales": ""},
        ],
    )

    assert result["success"] is True
    assert result["duplicate_rows"] == 1
    assert result["missing_by_column"]["sales"] == 2
    assert result["empty_by_column"]["sales"] == 1
    assert result["total_missing_values"] == 2
    assert result["total_empty_values"] == 1
    assert result["total_quality_issues"] == 4


def test_quality_clean_dataset():
    result = execute_data_analysis(
        operation="quality",
        data=[
            {"name": "A", "sales": 100},
            {"name": "B", "sales": 200},
        ],
    )

    assert result["success"] is True
    assert result["duplicate_rows"] == 0
    assert result["total_quality_issues"] == 0


def test_clean_duplicates():
    result = execute_data_analysis(
        operation="clean_duplicates",
        data=[
            {"name": "A", "sales": 100},
            {"name": "A", "sales": 100},
            {"name": "B", "sales": 200},
        ],
    )

    assert result["success"] is True
    assert result["removed_duplicates"] == 1
    assert result["cleaned_row_count"] == 2


def test_fill_missing():
    result = execute_data_analysis(
        operation="fill_missing",
        field="sales",
        value=0,
        data=[
            {"name": "A", "sales": None},
            {"name": "B", "sales": 200},
            {"name": "C"},
        ],
    )

    assert result["success"] is True
    assert result["filled_values"] == 2
    assert result["data"][0]["sales"] == 0
    assert result["data"][2]["sales"] == 0


def test_drop_missing():
    result = execute_data_analysis(
        operation="drop_missing",
        field="sales",
        data=[
            {"name": "A", "sales": 100},
            {"name": "B", "sales": None},
            {"name": "C", "sales": 300},
        ],
    )

    assert result["success"] is True
    assert result["removed_rows"] == 1
    assert result["cleaned_row_count"] == 2


def test_trim_text():
    result = execute_data_analysis(
        operation="trim_text",
        field="name",
        data=[
            {"name": "  Alice  "},
            {"name": "Bob"},
        ],
    )

    assert result["success"] is True
    assert result["changed_values"] == 1
    assert result["data"][0]["name"] == "Alice"

def test_kpi_aggregates_named_numeric_fields():
    result = execute_data_analysis(
        operation="kpi",
        data=[
            {"conversions": 5, "visits": 20},
            {"conversions": 10, "visits": 80},
        ],
        numerator="conversions",
        denominator="visits",
    )

    assert result["success"] is True
    assert result["numerator"] == 15
    assert result["denominator"] == 100
    assert result["rate"] == 0.15
    assert result["percentage"] == 15



def test_time_series_trend_sorts_rows_chronologically():
    result = execute_data_analysis(
        operation="trend",
        data=[
            {"period": "2025-03-01", "sales": 180},
            {"period": "2025-01-01", "sales": 100},
            {"period": "2025-02-01", "sales": 140},
        ],
        field="sales",
        time_field="period",
    )
    assert result["first_value"] == 100
    assert result["last_value"] == 180
    assert result["change"] == 80
    assert result["percent_change"] == 80
    assert result["point_count"] == 3
    assert result["start_time"].startswith("2025-01-01")
    assert result["end_time"].startswith("2025-03-01")


def test_time_series_trend_rejects_invalid_non_missing_time_value():
    with pytest.raises(ValueError, match="Invalid time value"):
        execute_data_analysis(
            operation="trend",
            data=[
                {"period": "2025-01-01", "sales": 100},
                {"period": "not-a-date", "sales": 120},
            ],
            field="sales",
            time_field="period",
        )


def test_time_series_trend_handles_zero_baseline_without_infinity():
    result = execute_data_analysis(
        operation="trend",
        data=[
            {"period": "2025-01-01", "sales": 0},
            {"period": "2025-02-01", "sales": 20},
        ],
        field="sales",
        time_field="period",
    )
    assert result["change"] == 20
    assert result["percent_change"] is None



def test_pearson_correlation_for_paired_numeric_fields():
    result = execute_data_analysis(
        operation="correlation",
        data=[
            {"advertising": 10, "sales": 20},
            {"advertising": 20, "sales": 40},
            {"advertising": 30, "sales": 60},
        ],
        field_x="advertising",
        field_y="sales",
    )
    assert result["success"] is True
    assert result["method"] == "pearson"
    assert result["count"] == 3
    assert result["pearson_correlation"] == pytest.approx(1.0)


def test_correlation_rejects_constant_field():
    with pytest.raises(ValueError, match="constant field"):
        execute_data_analysis(
            operation="correlation",
            data=[
                {"x": 5, "y": 1},
                {"x": 5, "y": 2},
            ],
            field_x="x",
            field_y="y",
        )



def test_simple_linear_regression_and_explicit_predictions():
    result = execute_data_analysis(
        operation="regression",
        data=[
            {"advertising": 1, "sales": 3},
            {"advertising": 2, "sales": 5},
            {"advertising": 3, "sales": 7},
        ],
        x_field="advertising",
        y_field="sales",
        predict_x=[4, 5],
    )
    assert result["success"] is True
    assert result["slope"] == pytest.approx(2.0)
    assert result["intercept"] == pytest.approx(1.0)
    assert result["r_squared"] == pytest.approx(1.0)
    assert result["predictions"] == [
        {"x": 4.0, "predicted_y": 9.0},
        {"x": 5.0, "predicted_y": 11.0},
    ]


def test_regression_rejects_constant_predictor():
    with pytest.raises(ValueError, match="constant predictor"):
        execute_data_analysis(
            operation="regression",
            data=[{"x": 1, "y": 2}, {"x": 1, "y": 3}],
            x_field="x",
            y_field="y",
        )
