from dataclasses import dataclass, field


@dataclass(frozen=True)
class AnalysisStep:
    operation: str
    arguments: dict = field(default_factory=dict)


@dataclass(frozen=True)
class AnalysisPlan:
    goal: str
    steps: list[AnalysisStep]
    reasoning_required: bool = True


class DataAnalysisPlanner:
    """Builds safe, deterministic analysis plans without executing them."""

    def plan(self, goal: str, data=None) -> AnalysisPlan:
        if not isinstance(goal, str) or not goal.strip():
            raise ValueError("Analysis goal must be a non-empty string.")

        text = goal.lower()

        steps = [
            AnalysisStep("quality"),
            AnalysisStep("profile"),
        ]

        fields = []
        numeric_fields = []
        categorical_fields = []

        if data is not None:
            if not isinstance(data, list) or not all(
                isinstance(row, dict) for row in data
            ):
                raise ValueError("data must be a list of dictionaries.")

            for row in data:
                for field, value in row.items():
                    if field not in fields:
                        fields.append(field)

                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        if field not in numeric_fields:
                            numeric_fields.append(field)
                    elif value is not None:
                        if field not in categorical_fields:
                            categorical_fields.append(field)

        if any(word in text for word in ("clean", "duplicate", "duplicates")):
            steps.append(AnalysisStep("clean_duplicates"))

        if any(word in text for word in ("trend", "growth", "decline", "change")):
            if numeric_fields:
                steps.append(
                    AnalysisStep(
                        "trend",
                        {"field": numeric_fields[0]},
                    )
                )

        if any(word in text for word in ("kpi", "rate", "ratio", "conversion")):
            if len(numeric_fields) >= 2:
                steps.append(
                    AnalysisStep(
                        "kpi",
                        {
                            "numerator": numeric_fields[0],
                            "denominator": numeric_fields[1],
                        },
                    )
                )

        if any(word in text for word in ("outlier", "outliers", "anomaly", "anomalies")):
            if numeric_fields:
                steps.append(
                    AnalysisStep(
                        "outliers",
                        {"field": numeric_fields[0]},
                    )
                )

        if any(word in text for word in ("group", "breakdown", "by region", "by product")):
            if categorical_fields:
                selected_field = categorical_fields[0]

                for candidate in categorical_fields:
                    if candidate.lower() in text:
                        selected_field = candidate
                        break

                arguments = {"group_by": selected_field}

                for candidate in numeric_fields:
                    if candidate.lower() in text:
                        arguments["value_field"] = candidate
                        break

                if "value_field" not in arguments and numeric_fields:
                    arguments["value_field"] = numeric_fields[0]

                steps.append(AnalysisStep("group", arguments))

        if any(word in text for word in ("filter", "where", "only")):
            if categorical_fields:
                steps.append(
                    AnalysisStep(
                        "filter",
                        {"field": categorical_fields[0]},
                    )
                )

        if any(word in text for word in ("summary", "summarize", "statistics", "statistical")):
            if numeric_fields:
                steps.append(
                    AnalysisStep(
                        "summary",
                        {"field": numeric_fields[0]},
                    )
                )

        return AnalysisPlan(
            goal=goal.strip(),
            steps=steps,
            reasoning_required=True,
        )
