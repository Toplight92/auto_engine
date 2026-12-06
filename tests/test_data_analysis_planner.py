import pytest

from app.core.data_analysis_planner import (
    AnalysisPlan,
    DataAnalysisPlanner,
)


DATA = [
    {"name": "A", "region": "Lagos", "sales": 100, "orders": 10},
    {"name": "B", "region": "Abuja", "sales": 200, "orders": 20},
    {"name": "C", "region": "Lagos", "sales": 150, "orders": 15},
]


def operations(plan):
    return [step.operation for step in plan.steps]


def step(plan, operation):
    return next(item for item in plan.steps if item.operation == operation)


def test_basic_plan():
    plan = DataAnalysisPlanner().plan("Analyze this dataset", DATA)

    assert isinstance(plan, AnalysisPlan)
    assert operations(plan)[:2] == ["quality", "profile"]
    assert plan.reasoning_required is True


def test_trend_uses_numeric_field():
    plan = DataAnalysisPlanner().plan("Analyze the sales trend", DATA)

    trend = step(plan, "trend")

    assert trend.arguments["field"] == "sales"


def test_kpi_uses_numeric_fields():
    plan = DataAnalysisPlanner().plan("Calculate the conversion KPI", DATA)

    kpi = step(plan, "kpi")

    assert kpi.arguments["numerator"] == "sales"
    assert kpi.arguments["denominator"] == "orders"


def test_outlier_uses_numeric_field():
    plan = DataAnalysisPlanner().plan("Find outliers", DATA)

    outliers = step(plan, "outliers")

    assert outliers.arguments["field"] == "sales"


def test_group_uses_categorical_and_numeric_fields():
    plan = DataAnalysisPlanner().plan("Break down sales by region", DATA)

    group = step(plan, "group")

    assert group.arguments["group_by"] == "region"
    assert group.arguments["value_field"] == "sales"


def test_cleaning_plan():
    plan = DataAnalysisPlanner().plan(
        "Clean duplicate records before analyzing",
        DATA,
    )

    assert "clean_duplicates" in operations(plan)


def test_summary_uses_numeric_field():
    plan = DataAnalysisPlanner().plan(
        "Give me a statistical summary",
        DATA,
    )

    summary = step(plan, "summary")

    assert summary.arguments["field"] == "sales"


def test_no_numeric_field_skips_numeric_analysis():
    data = [
        {"name": "A", "region": "Lagos"},
        {"name": "B", "region": "Abuja"},
    ]

    plan = DataAnalysisPlanner().plan(
        "Analyze the sales trend and find outliers",
        data,
    )

    assert "trend" not in operations(plan)
    assert "outliers" not in operations(plan)


def test_invalid_data_rejected():
    with pytest.raises(ValueError):
        DataAnalysisPlanner().plan("Analyze data", ["invalid"])


def test_empty_goal_rejected():
    with pytest.raises(ValueError):
        DataAnalysisPlanner().plan("")


def test_whitespace_goal_rejected():
    with pytest.raises(ValueError):
        DataAnalysisPlanner().plan("   ")



def test_explicit_numeric_field_is_selected_instead_of_first_column():
    data = [
        {"orders": 10, "sales": 100},
        {"orders": 20, "sales": 200},
    ]
    plan = DataAnalysisPlanner().plan("Show the sales trend", data)
    assert step(plan, "trend").arguments["field"] == "sales"


def test_mixed_type_column_is_not_treated_as_numeric():
    data = [
        {"region": "Lagos", "sales": 100},
        {"region": 2, "sales": 200},
    ]
    plan = DataAnalysisPlanner().plan("Find the sales trend and group by region", data)
    assert step(plan, "trend").arguments["field"] == "sales"
    group = step(plan, "group")
    assert group.arguments["group_by"] == "region"
    assert group.arguments["value_field"] == "sales"


def test_average_request_creates_numeric_summary():
    plan = DataAnalysisPlanner().plan("Calculate the average sales", DATA)
    assert step(plan, "summary").arguments["field"] == "sales"


def test_filter_without_a_comparison_value_is_not_planned():
    plan = DataAnalysisPlanner().plan("Filter the records", DATA)
    assert "filter" not in operations(plan)



def test_trend_plan_includes_detected_time_column():
    data = [
        {"period": "2025-01-01", "sales": 100},
        {"period": "2025-02-01", "sales": 120},
    ]
    plan = DataAnalysisPlanner().plan("Show sales trend over period", data)
    assert step(plan, "trend").arguments == {
        "field": "sales",
        "time_field": "period",
    }



def test_correlation_plan_selects_requested_numeric_columns():
    data = [
        {"visits": 10, "sales": 100, "cost": 5},
        {"visits": 20, "sales": 200, "cost": 10},
    ]
    plan = DataAnalysisPlanner().plan(
        "Find the correlation between sales and cost",
        data,
    )
    correlation = step(plan, "correlation")
    assert correlation.arguments == {"field_x": "sales", "field_y": "cost"}



def test_regression_plan_maps_target_from_feature_request():
    data = [
        {"advertising": 10, "sales": 100},
        {"advertising": 20, "sales": 200},
    ]
    plan = DataAnalysisPlanner().plan(
        "Predict sales from advertising using regression",
        data,
    )
    regression = step(plan, "regression")
    assert regression.arguments == {
        "x_field": "advertising",
        "y_field": "sales",
    }
