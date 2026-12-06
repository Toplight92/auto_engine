from dataclasses import dataclass

from app.core.data_analysis_planner import AnalysisPlan
from app.tools.executor import tool_executor


@dataclass(frozen=True)
class AnalysisExecutionResult:
    success: bool
    results: list
    error: str | None = None


class DataAnalysisExecutor:
    """Execute validated analysis steps as a data-flow pipeline.

    Transformations and source queries feed their resulting records into the
    next step, allowing (for example) SQL extraction followed by local Python
    analysis without pretending the two engines are one provider.
    """

    def __init__(self, executor=None):
        self.executor = executor or tool_executor

    @staticmethod
    def _valid_records(value):
        return (
            isinstance(value, list)
            and all(isinstance(row, dict) for row in value)
        )

    def execute(self, plan: AnalysisPlan, data=None):
        if not isinstance(plan, AnalysisPlan):
            raise TypeError("plan must be an AnalysisPlan.")

        if data is not None and not self._valid_records(data):
            raise ValueError("data must be a list of dictionaries.")

        if data is None and (
            not plan.steps or plan.steps[0].operation != "sql_query"
        ):
            raise ValueError(
                "data is required unless the plan begins with a SQL source query."
            )

        working_data = [dict(row) for row in data] if data is not None else None
        results = []

        for analysis_step in plan.steps:
            operation = analysis_step.operation
            arguments = dict(analysis_step.arguments)
            arguments["operation"] = operation

            if operation == "sql_query":
                # SQL is a source operation. It must not inherit a previous
                # in-memory dataset or an unrelated backend's arguments.
                arguments.setdefault("backend", "sql")
            else:
                if working_data is None:
                    return AnalysisExecutionResult(
                        success=False,
                        results=results,
                        error=(
                            f"Operation {operation!r} requires records from "
                            "an earlier source or the supplied dataset."
                        ),
                    )
                arguments["data"] = working_data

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

            output = result.output
            results.append(
                {
                    "operation": operation,
                    "result": output,
                }
            )

            # Prefer an explicit transformed dataset. SQL and filter operations
            # expose their selected records as rows. Other analytical summaries
            # do not replace the working dataset.
            next_data = None
            if isinstance(output, dict):
                if self._valid_records(output.get("data")):
                    next_data = output["data"]
                elif self._valid_records(output.get("rows")):
                    next_data = output["rows"]

            if next_data is not None:
                working_data = [dict(row) for row in next_data]

        return AnalysisExecutionResult(
            success=True,
            results=results,
        )
