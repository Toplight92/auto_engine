import re
from datetime import date, datetime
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
    """Build safe plans using observed column types and user-mentioned fields."""

    @staticmethod
    def _is_temporal(value):
        if isinstance(value, (date, datetime)):
            return True
        if not isinstance(value, str):
            return False
        candidate = value.strip()
        if not candidate or not any(char in candidate for char in ("-", "T", ":")):
            return False
        try:
            datetime.fromisoformat(candidate.replace("Z", "+00:00"))
            return True
        except ValueError:
            try:
                date.fromisoformat(candidate)
                return True
            except ValueError:
                return False

    @staticmethod
    def _mentioned_fields(candidates, goal):
        """Return candidate columns explicitly named in the request, longest first."""
        matches = []
        for candidate in candidates:
            if not isinstance(candidate, str) or not candidate.strip():
                continue
            pattern = r"(?<!\w)" + re.escape(candidate.strip().casefold()) + r"(?!\w)"
            if re.search(pattern, goal.casefold()):
                matches.append(candidate)
        return sorted(matches, key=lambda value: (goal.casefold().find(value.casefold()), -len(value)))

    @classmethod
    def _select_field(cls, candidates, goal, *, exclude=()):
        excluded = set(exclude)
        available = [name for name in candidates if name not in excluded]
        mentioned = cls._mentioned_fields(available, goal)
        return mentioned[0] if mentioned else (available[0] if available else None)

    def plan(self, goal: str, data=None) -> AnalysisPlan:
        if not isinstance(goal, str) or not goal.strip():
            raise ValueError("Analysis goal must be a non-empty string.")

        text = goal.lower()
        steps = [AnalysisStep("quality"), AnalysisStep("profile")]

        fields = []
        observed_values = {}

        if data is not None:
            if not isinstance(data, list) or not all(
                isinstance(row, dict) for row in data
            ):
                raise ValueError("data must be a list of dictionaries.")

            for row in data:
                for name, value in row.items():
                    if name not in fields:
                        fields.append(name)
                    if value is not None:
                        observed_values.setdefault(name, []).append(value)

        numeric_fields = []
        categorical_fields = []
        temporal_fields = []
        for name in fields:
            values = observed_values.get(name, [])
            is_numeric = bool(values) and all(
                isinstance(value, (int, float)) and not isinstance(value, bool)
                for value in values
            )
            is_temporal = bool(values) and all(
                self._is_temporal(value) for value in values
            )
            if is_numeric:
                numeric_fields.append(name)
            elif is_temporal:
                temporal_fields.append(name)
            else:
                categorical_fields.append(name)

        primary_numeric = self._select_field(numeric_fields, text)
        primary_category = self._select_field(categorical_fields, text)
        primary_time = self._select_field(temporal_fields, text)

        if any(word in text for word in ("clean", "duplicate", "duplicates")):
            steps.append(AnalysisStep("clean_duplicates"))

        if any(word in text for word in ("trend", "growth", "decline", "change")):
            if primary_numeric:
                arguments = {"field": primary_numeric}
                if primary_time:
                    arguments["time_field"] = primary_time
                steps.append(AnalysisStep("trend", arguments))

        if any(word in text for word in ("kpi", "rate", "ratio", "conversion")):
            if len(numeric_fields) >= 2:
                mentioned = self._mentioned_fields(numeric_fields, text)
                ordered = mentioned + [
                    name for name in numeric_fields if name not in mentioned
                ]
                steps.append(
                    AnalysisStep(
                        "kpi",
                        {"numerator": ordered[0], "denominator": ordered[1]},
                    )
                )

        if any(word in text for word in ("outlier", "outliers", "anomaly", "anomalies")):
            if primary_numeric:
                steps.append(AnalysisStep("outliers", {"field": primary_numeric}))

        if any(word in text for word in ("correlation", "correlate", "correlated")):
            if len(numeric_fields) >= 2:
                mentioned = self._mentioned_fields(numeric_fields, text)
                ordered = mentioned + [
                    name for name in numeric_fields if name not in mentioned
                ]
                steps.append(
                    AnalysisStep(
                        "correlation",
                        {"field_x": ordered[0], "field_y": ordered[1]},
                    )
                )

        if any(word in text for word in ("regression", "predict", "prediction")):
            if len(numeric_fields) >= 2:
                mentioned = self._mentioned_fields(numeric_fields, text)
                ordered = mentioned + [
                    name for name in numeric_fields if name not in mentioned
                ]
                # "Predict target from feature" names the target first.
                if len(mentioned) >= 2:
                    x_field, y_field = ordered[1], ordered[0]
                else:
                    x_field, y_field = ordered[0], ordered[1]
                steps.append(
                    AnalysisStep(
                        "regression",
                        {"x_field": x_field, "y_field": y_field},
                    )
                )

        if any(word in text for word in ("group", "breakdown", "by region", "by product")):
            if primary_category:
                arguments = {"group_by": primary_category}
                value_field = self._select_field(
                    numeric_fields, text, exclude=(primary_category,)
                )
                if value_field:
                    arguments["value_field"] = value_field
                if value_field:
                    steps.append(AnalysisStep("group", arguments))

        if any(word in text for word in ("filter", "where", "only")):
            # A filter step needs both a field and a comparison value. The current
            # request grammar does not safely infer arbitrary predicates, so do
            # not generate an incomplete filter that would silently match nulls.
            pass

        if any(
            word in text
            for word in (
                "summary", "summarize", "statistics", "statistical",
                "average", "mean", "median", "minimum", "maximum",
                "standard deviation",
            )
        ):
            if primary_numeric:
                steps.append(AnalysisStep("summary", {"field": primary_numeric}))

        return AnalysisPlan(
            goal=goal.strip(),
            steps=steps,
            reasoning_required=True,
        )
