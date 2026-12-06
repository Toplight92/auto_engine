from app.core.data_analysis_executor import (
    AnalysisExecutionResult,
    DataAnalysisExecutor,
)
from app.core.data_analysis_planner import DataAnalysisPlanner


DATA = [
    {"name": "A", "region": "Lagos", "sales": 100, "orders": 10},
    {"name": "B", "region": "Abuja", "sales": 200, "orders": 20},
    {"name": "C", "region": "Lagos", "sales": 150, "orders": 15},
]


def test_analysis_executor_runs_plan():
    planner = DataAnalysisPlanner()
    plan = planner.plan("Give me a summary of the sales", DATA)

    result = DataAnalysisExecutor().execute(plan, DATA)

    assert isinstance(result, AnalysisExecutionResult)
    assert result.success is True
    assert len(result.results) >= 2


def test_analysis_executor_uses_planned_field():
    planner = DataAnalysisPlanner()
    plan = planner.plan("Analyze the sales trend", DATA)

    result = DataAnalysisExecutor().execute(plan, DATA)

    assert result.success is True

    trend = next(
        item for item in result.results
        if item["operation"] == "trend"
    )

    assert trend["result"]["field"] == "sales"


def test_analysis_executor_grouping():
    planner = DataAnalysisPlanner()
    plan = planner.plan("Break down sales by region", DATA)

    result = DataAnalysisExecutor().execute(plan, DATA)

    assert result.success is True

    group = next(
        item for item in result.results
        if item["operation"] == "group"
    )

    assert group["result"]["group_by"] == "region"


def test_invalid_plan_rejected():
    try:
        DataAnalysisExecutor().execute(None, DATA)
        assert False
    except TypeError:
        pass

def test_analysis_executor_runs_kpi_with_planned_field_names():
    data = [
        {"conversions": 5, "visits": 20},
        {"conversions": 10, "visits": 80},
    ]
    plan = DataAnalysisPlanner().plan("Calculate the conversion KPI", data)

    result = DataAnalysisExecutor().execute(plan, data)

    assert result.success is True
    kpi = next(item["result"] for item in result.results if item["operation"] == "kpi")
    assert kpi["numerator"] == 15
    assert kpi["denominator"] == 100
    assert kpi["percentage"] == 15
