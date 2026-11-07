from dataclasses import dataclass

from app.core.data_analysis_planner import AnalysisPlan
from app.tools.executor import tool_executor


@dataclass(frozen=True)
class AnalysisExecutionResult:
    success: bool
    results: list
    error: str | None = None


class DataAnalysisExecutor:
    """Executes a validated analysis plan through ToolExecutor."""

    def __init__(self, executor=None):
        self.executor = executor or tool_executor

    def execute(self, plan: AnalysisPlan, data):
        if not isinstance(plan, AnalysisPlan):
            raise TypeError("plan must be an AnalysisPlan.")

        if not isinstance(data, list) or not all(
            isinstance(row, dict) for row in data
        ):
            raise ValueError("data must be a list of dictionaries.")

        results = []

        for analysis_step in plan.steps:
            arguments = dict(analysis_step.arguments)
            arguments["operation"] = analysis_step.operation
            arguments["data"] = data

            result = self.executor.execute(
                "data_analysis",
                **arguments,
            )

            if not result.success:
                return AnalysisExecutionResult(
                    success=False,
                    results=results,
                    error=result.error,
                )

            results.append(
                {
                    "operation": analysis_step.operation,
                    "result": result.output,
                }
            )

        return AnalysisExecutionResult(
            success=True,
            results=results,
        )
