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



def test_executor_passes_cleaned_records_to_the_next_analysis_step():
    from app.core.data_analysis_planner import AnalysisPlan, AnalysisStep

    plan = AnalysisPlan(
        goal="Remove duplicate rows then summarize sales",
        steps=[
            AnalysisStep("clean_duplicates"),
            AnalysisStep("summary", {"field": "sales"}),
        ],
    )
    data = [
        {"sales": 100},
        {"sales": 100},
        {"sales": 300},
    ]

    result = DataAnalysisExecutor().execute(plan, data)

    assert result.success is True
    summary = result.results[-1]["result"]
    assert summary["count"] == 2
    assert summary["mean"] == 200


def test_sql_source_can_feed_local_python_analysis(tmp_path, monkeypatch):
    import sqlite3
    from types import SimpleNamespace

    from app.core.data_analysis_planner import AnalysisPlan, AnalysisStep
    from app.tools.implementations.data_analysis import (
        analytics_backend_registry,
        execute_data_analysis,
    )

    database_path = tmp_path / "client_data.sqlite"
    connection = sqlite3.connect(database_path)
    connection.execute("CREATE TABLE sales (region TEXT, sales REAL)")
    connection.executemany(
        "INSERT INTO sales (region, sales) VALUES (?, ?)",
        [("Lagos", 100), ("Abuja", 200)],
    )
    connection.commit()
    connection.close()

    sql_backend = analytics_backend_registry.get("sql")
    monkeypatch.setattr(
        sql_backend,
        "connection_factory",
        lambda: sqlite3.connect(database_path),
    )

    class RoutingExecutor:
        def execute(self, tool_name, **kwargs):
            try:
                output = execute_data_analysis(**kwargs)
                return SimpleNamespace(success=True, output=output, error=None)
            except Exception as exc:
                return SimpleNamespace(success=False, output=None, error=str(exc))

    plan = AnalysisPlan(
        goal="Read SQL sales then summarize with Python",
        steps=[
            AnalysisStep(
                "sql_query",
                {"sql": "SELECT region, sales FROM sales ORDER BY sales"},
            ),
            AnalysisStep("summary", {"field": "sales"}),
        ],
    )

    result = DataAnalysisExecutor(executor=RoutingExecutor()).execute(plan)

    assert result.success is True
    sql_result = result.results[0]["result"]
    assert sql_result["execution_backend"] == "sql"
    summary = result.results[1]["result"]
    assert summary["execution_backend"] == "local_python"
    assert summary["count"] == 2
    assert summary["mean"] == 150
