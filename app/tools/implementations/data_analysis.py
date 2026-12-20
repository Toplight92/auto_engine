"""Local data analysis capability for Auto Engine."""

from __future__ import annotations

from datetime import date, datetime, time, timezone
from statistics import mean, median, pstdev
from typing import Any, Dict, List


SUPPORTED_OPERATIONS = {
    "quality",
    "clean_duplicates",
    "fill_missing",
    "drop_missing",
    "trim_text",
    "profile",
    "summary",
    "group",
    "filter",
    "trend",
    "kpi",
    "outliers",
    "correlation",
    "regression",
}


def _records(data: Any) -> List[Dict[str, Any]]:
    if not isinstance(data, list):
        raise ValueError("data must be a list of dictionaries.")

    if not all(isinstance(row, dict) for row in data):
        raise ValueError("Every data row must be a dictionary.")

    return data


def _numeric_values(data: List[Dict[str, Any]], field: str) -> List[float]:
    values = []

    for row in data:
        value = row.get(field)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            values.append(float(value))

    return values


def _parse_time_value(value: Any):
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime.combine(value, time.min)
    elif isinstance(value, str):
        candidate = value.strip()
        try:
            parsed = datetime.fromisoformat(candidate.replace("Z", "+00:00"))
        except ValueError:
            try:
                parsed = datetime.combine(date.fromisoformat(candidate), time.min)
            except ValueError:
                return None
    else:
        return None

    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _execute_local_python_analysis(**kwargs: Any) -> Dict[str, Any]:
    """Analyze structured records locally without external services."""

    operation = str(kwargs.get("operation", "")).strip().lower()

    if operation not in SUPPORTED_OPERATIONS:
        raise ValueError(f"Unsupported data analysis operation: {operation}")

    data = _records(kwargs.get("data", []))

    if operation == "clean_duplicates":
        seen = set()
        cleaned = []
        removed = 0

        for row in data:
            key = tuple(sorted((str(k), repr(v)) for k, v in row.items()))

            if key in seen:
                removed += 1
                continue

            seen.add(key)
            cleaned.append(dict(row))

        return {
            "success": True,
            "operation": operation,
            "data": cleaned,
            "original_row_count": len(data),
            "cleaned_row_count": len(cleaned),
            "removed_duplicates": removed,
            "execution_mode": "local_reference",
            "provider_contacted": False,
        }

    if operation == "fill_missing":
        field = kwargs.get("field")
        value = kwargs.get("value")

        if not field:
            return {
                "success": False,
                "operation": operation,
                "error": "field is required",
            }

        cleaned = []
        filled = 0

        for row in data:
            new_row = dict(row)

            if field not in new_row or new_row[field] is None:
                new_row[field] = value
                filled += 1

            cleaned.append(new_row)

        return {
            "success": True,
            "operation": operation,
            "data": cleaned,
            "filled_values": filled,
            "execution_mode": "local_reference",
            "provider_contacted": False,
        }

    if operation == "drop_missing":
        field = kwargs.get("field")

        cleaned = []
        removed = 0

        for row in data:
            if field:
                missing = field not in row or row[field] is None
            else:
                missing = any(value is None for value in row.values())

            if missing:
                removed += 1
            else:
                cleaned.append(dict(row))

        return {
            "success": True,
            "operation": operation,
            "data": cleaned,
            "original_row_count": len(data),
            "cleaned_row_count": len(cleaned),
            "removed_rows": removed,
            "execution_mode": "local_reference",
            "provider_contacted": False,
        }

    if operation == "trim_text":
        field = kwargs.get("field")

        cleaned = []
        changed = 0

        for row in data:
            new_row = dict(row)

            fields = [field] if field else list(new_row.keys())

            for name in fields:
                value = new_row.get(name)

                if isinstance(value, str):
                    trimmed = value.strip()

                    if trimmed != value:
                        new_row[name] = trimmed
                        changed += 1

            cleaned.append(new_row)

        return {
            "success": True,
            "operation": operation,
            "data": cleaned,
            "changed_values": changed,
            "execution_mode": "local_reference",
            "provider_contacted": False,
        }

    if operation == "quality":
        column_names = []
        for row in data:
            for key in row:
                if key not in column_names:
                    column_names.append(key)

        missing_by_column = {}
        empty_by_column = {}

        for field in column_names:
            missing = 0
            empty = 0

            for row in data:
                value = row.get(field)

                if value is None:
                    missing += 1
                elif isinstance(value, str) and not value.strip():
                    empty += 1

            if missing:
                missing_by_column[field] = missing

            if empty:
                empty_by_column[field] = empty

        seen = set()
        duplicate_rows = 0

        for row in data:
            key = tuple(sorted((str(k), repr(v)) for k, v in row.items()))

            if key in seen:
                duplicate_rows += 1
            else:
                seen.add(key)

        total_missing = sum(missing_by_column.values())
        total_empty = sum(empty_by_column.values())

        return {
            "success": True,
            "operation": operation,
            "row_count": len(data),
            "column_count": len(column_names),
            "missing_by_column": missing_by_column,
            "empty_by_column": empty_by_column,
            "duplicate_rows": duplicate_rows,
            "total_missing_values": total_missing,
            "total_empty_values": total_empty,
            "total_quality_issues": (
                total_missing
                + total_empty
                + duplicate_rows
            ),
            "execution_mode": "local_reference",
            "provider_contacted": False,
        }

    if operation == "profile":
        if not data:
            return {
                "success": True,
                "operation": operation,
                "row_count": 0,
                "columns": {},
                "execution_mode": "local_reference",
                "provider_contacted": False,
            }

        column_names = []
        for row in data:
            for key in row:
                if key not in column_names:
                    column_names.append(key)

        columns = {}

        for field in column_names:
            values = [row.get(field) for row in data]
            non_missing = [value for value in values if value is not None]
            missing = len(values) - len(non_missing)

            numeric = [
                value
                for value in non_missing
                if isinstance(value, (int, float))
                and not isinstance(value, bool)
            ]

            if numeric:
                data_type = "numeric"
            elif non_missing:
                data_type = "categorical"
            else:
                data_type = "unknown"

            columns[field] = {
                "data_type": data_type,
                "count": len(values),
                "missing": missing,
                "missing_percentage": (missing / len(values)) * 100,
                "unique_values": len(set(map(str, non_missing))),
            }

        return {
            "success": True,
            "operation": operation,
            "row_count": len(data),
            "column_count": len(column_names),
            "columns": columns,
            "execution_mode": "local_reference",
            "provider_contacted": False,
        }

    if operation == "summary":
        field = kwargs.get("field")

        if not isinstance(field, str) or not field.strip():
            raise ValueError("A numeric field is required.")

        values = _numeric_values(data, field.strip())

        if not values:
            raise ValueError("No numeric values found for the requested field.")

        return {
            "success": True,
            "operation": operation,
            "field": field.strip(),
            "count": len(values),
            "mean": mean(values),
            "median": median(values),
            "minimum": min(values),
            "maximum": max(values),
            "standard_deviation": pstdev(values) if len(values) > 1 else 0.0,
            "execution_mode": "local_reference",
            "provider_contacted": False,
        }

    if operation == "group":
        group_by = kwargs.get("group_by")
        value_field = kwargs.get("value_field")

        if not isinstance(group_by, str) or not group_by.strip():
            raise ValueError("group_by is required.")

        if not isinstance(value_field, str) or not value_field.strip():
            raise ValueError("value_field is required.")

        groups: Dict[str, List[float]] = {}

        for row in data:
            group = str(row.get(group_by.strip(), ""))
            value = row.get(value_field.strip())

            if isinstance(value, (int, float)) and not isinstance(value, bool):
                groups.setdefault(group, []).append(float(value))

        result = {
            key: {
                "count": len(values),
                "total": sum(values),
                "average": mean(values),
            }
            for key, values in groups.items()
        }

        return {
            "success": True,
            "operation": operation,
            "group_by": group_by.strip(),
            "value_field": value_field.strip(),
            "groups": result,
            "execution_mode": "local_reference",
            "provider_contacted": False,
        }

    if operation == "filter":
        field = kwargs.get("field")
        value = kwargs.get("value")

        if not isinstance(field, str) or not field.strip():
            raise ValueError("field is required.")

        filtered = [
            row for row in data
            if row.get(field.strip()) == value
        ]

        return {
            "success": True,
            "operation": operation,
            "count": len(filtered),
            "rows": filtered,
            "execution_mode": "local_reference",
            "provider_contacted": False,
        }

    if operation == "trend":
        field = kwargs.get("field")
        time_field = kwargs.get("time_field")

        if not isinstance(field, str) or not field.strip():
            raise ValueError("A numeric field is required.")

        if time_field is not None:
            if not isinstance(time_field, str) or not time_field.strip():
                raise ValueError("time_field must be a non-empty column name.")
            pairs = []
            for row in data:
                raw_time = row.get(time_field)
                raw_value = row.get(field.strip())
                if raw_time is None or raw_value is None:
                    continue
                if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
                    continue
                parsed_time = _parse_time_value(raw_time)
                if parsed_time is None:
                    raise ValueError(
                        f"Invalid time value in {time_field}: {raw_time!r}"
                    )
                pairs.append((parsed_time, float(raw_value)))
            pairs.sort(key=lambda item: item[0])
            values = [value for _, value in pairs]
            if len(values) < 2:
                raise ValueError(
                    "At least two valid time-and-numeric-value pairs are required."
                )
            start_time = pairs[0][0].isoformat()
            end_time = pairs[-1][0].isoformat()
        else:
            values = _numeric_values(data, field.strip())
            start_time = None
            end_time = None

        if len(values) < 2:
            raise ValueError("At least two numeric values are required.")

        change = values[-1] - values[0]
        direction = (
            "increasing"
            if change > 0
            else "decreasing"
            if change < 0
            else "stable"
        )

        return {
            "success": True,
            "operation": operation,
            "field": field.strip(),
            "time_field": time_field,
            "start_time": start_time,
            "end_time": end_time,
            "point_count": len(values),
            "first_value": values[0],
            "last_value": values[-1],
            "change": change,
            "percent_change": (change / values[0] * 100) if values[0] != 0 else None,
            "direction": direction,
            "execution_mode": "local_reference",
            "provider_contacted": False,
        }

    if operation == "regression":
        x_field = kwargs.get("x_field")
        y_field = kwargs.get("y_field")
        if not isinstance(x_field, str) or not x_field.strip():
            raise ValueError("x_field is required for regression.")
        if not isinstance(y_field, str) or not y_field.strip():
            raise ValueError("y_field is required for regression.")
        if x_field.strip() == y_field.strip():
            raise ValueError("Regression requires two different numeric fields.")

        pairs = []
        for row in data:
            x_value = row.get(x_field.strip())
            y_value = row.get(y_field.strip())
            if (
                isinstance(x_value, (int, float))
                and not isinstance(x_value, bool)
                and isinstance(y_value, (int, float))
                and not isinstance(y_value, bool)
            ):
                pairs.append((float(x_value), float(y_value)))

        if len(pairs) < 2:
            raise ValueError("At least two paired numeric observations are required.")

        x_mean = mean(x for x, _ in pairs)
        y_mean = mean(y for _, y in pairs)
        x_sum_squares = sum((x - x_mean) ** 2 for x, _ in pairs)
        if x_sum_squares == 0:
            raise ValueError("Regression cannot use a constant predictor field.")

        slope = sum(
            (x - x_mean) * (y - y_mean) for x, y in pairs
        ) / x_sum_squares
        intercept = y_mean - slope * x_mean
        fitted = [intercept + slope * x for x, _ in pairs]
        residual_sum_squares = sum(
            (actual - predicted) ** 2
            for (_, actual), predicted in zip(pairs, fitted)
        )
        total_sum_squares = sum(
            (actual - y_mean) ** 2 for _, actual in pairs
        )
        r_squared = (
            1 - residual_sum_squares / total_sum_squares
            if total_sum_squares else None
        )

        raw_predict_x = kwargs.get("predict_x", [])
        if not isinstance(raw_predict_x, (list, tuple)):
            raise TypeError("predict_x must be a list or tuple of numeric values.")
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float))
            for value in raw_predict_x
        ):
            raise ValueError("Every predict_x value must be numeric.")
        predictions = [
            {"x": float(value), "predicted_y": intercept + slope * float(value)}
            for value in raw_predict_x
        ]

        return {
            "success": True,
            "operation": operation,
            "x_field": x_field.strip(),
            "y_field": y_field.strip(),
            "count": len(pairs),
            "slope": slope,
            "intercept": intercept,
            "r_squared": r_squared,
            "fitted_values": fitted,
            "predictions": predictions,
            "method": "ordinary_least_squares_simple_linear_regression",
            "execution_mode": "local_reference",
            "provider_contacted": False,
        }

    if operation == "correlation":
        field_x = kwargs.get("field_x")
        field_y = kwargs.get("field_y")
        if not isinstance(field_x, str) or not field_x.strip():
            raise ValueError("field_x is required for correlation.")
        if not isinstance(field_y, str) or not field_y.strip():
            raise ValueError("field_y is required for correlation.")
        if field_x.strip() == field_y.strip():
            raise ValueError("Correlation requires two different numeric fields.")

        pairs = []
        for row in data:
            x_value = row.get(field_x.strip())
            y_value = row.get(field_y.strip())
            if (
                isinstance(x_value, (int, float))
                and not isinstance(x_value, bool)
                and isinstance(y_value, (int, float))
                and not isinstance(y_value, bool)
            ):
                pairs.append((float(x_value), float(y_value)))

        if len(pairs) < 2:
            raise ValueError("At least two paired numeric observations are required.")

        x_mean = mean(x for x, _ in pairs)
        y_mean = mean(y for _, y in pairs)
        numerator = sum((x - x_mean) * (y - y_mean) for x, y in pairs)
        x_sum_squares = sum((x - x_mean) ** 2 for x, _ in pairs)
        y_sum_squares = sum((y - y_mean) ** 2 for _, y in pairs)
        denominator = (x_sum_squares * y_sum_squares) ** 0.5

        if denominator == 0:
            raise ValueError("Correlation is undefined for a constant field.")

        return {
            "success": True,
            "operation": operation,
            "field_x": field_x.strip(),
            "field_y": field_y.strip(),
            "count": len(pairs),
            "pearson_correlation": numerator / denominator,
            "method": "pearson",
            "execution_mode": "local_reference",
            "provider_contacted": False,
        }

    if operation == "kpi":
        numerator = kwargs.get("numerator")
        denominator = kwargs.get("denominator")

        if isinstance(numerator, str) and numerator.strip():
            numerator_field = numerator.strip()
            numerator_values = _numeric_values(data, numerator_field)
            if not numerator_values:
                raise ValueError(
                    f"No numeric values found for numerator field: {numerator_field}"
                )
            numerator = sum(numerator_values)
        elif not isinstance(numerator, (int, float)) or isinstance(numerator, bool):
            raise ValueError("numerator must be numeric or a numeric field name.")

        if isinstance(denominator, str) and denominator.strip():
            denominator_field = denominator.strip()
            denominator_values = _numeric_values(data, denominator_field)
            if not denominator_values:
                raise ValueError(
                    f"No numeric values found for denominator field: {denominator_field}"
                )
            denominator = sum(denominator_values)
        elif not isinstance(denominator, (int, float)) or isinstance(denominator, bool):
            raise ValueError("denominator must be numeric or a numeric field name.")

        if denominator == 0:
            raise ValueError("denominator cannot be zero.")

        return {
            "success": True,
            "operation": operation,
            "numerator": numerator,
            "denominator": denominator,
            "rate": numerator / denominator,
            "percentage": (numerator / denominator) * 100,
            "execution_mode": "local_reference",
            "provider_contacted": False,
        }

    field = kwargs.get("field")

    if not isinstance(field, str) or not field.strip():
        raise ValueError("A numeric field is required.")

    values = _numeric_values(data, field.strip())

    if len(values) < 3:
        raise ValueError("At least three numeric values are required.")

    average = mean(values)
    deviation = pstdev(values)

    if deviation == 0:
        outliers = []
    else:
        threshold = float(kwargs.get("threshold", 2.0))
        outliers = [
            value
            for value in values
            if abs(value - average) / deviation > threshold
        ]

    return {
        "success": True,
        "operation": operation,
        "field": field.strip(),
        "outliers": outliers,
        "count": len(outliers),
        "execution_mode": "local_reference",
        "provider_contacted": False,
    }


def register_data_analysis_implementation(executor: Any) -> None:
    """Register the data analysis implementation."""

    executor.register_implementation(
        "data_analysis",
        execute_data_analysis,
    )


class LocalPythonAnalyticsBackend:
    """In-process Python backend for structured-record analytics."""

    name = "local_python"
    supported_operations = frozenset(SUPPORTED_OPERATIONS)

    def availability(self):
        from app.core.analytics.backends import BackendAvailability

        return BackendAvailability(available=True)

    def execute(self, operation: str, **kwargs: Any) -> Dict[str, Any]:
        return _execute_local_python_analysis(
            operation=operation,
            **kwargs,
        )


from app.core.analytics.backends import AnalyticsBackendRegistry
from app.core.analytics.router import AnalyticsRouter
from app.core.analytics.sql import SQLAnalyticsBackend

analytics_backend_registry = AnalyticsBackendRegistry()
analytics_backend_registry.register(LocalPythonAnalyticsBackend())
# Registered but unavailable until a read-only connection factory is configured.
analytics_backend_registry.register(SQLAnalyticsBackend())
analytics_router = AnalyticsRouter(analytics_backend_registry)


def execute_data_analysis(**kwargs: Any) -> Dict[str, Any]:
    """Route an analysis request to an available registered backend."""

    arguments = dict(kwargs)
    operation = arguments.pop("operation", "")
    backend = arguments.pop("backend", None)
    return analytics_router.execute(
        operation=operation,
        backend=backend,
        **arguments,
    )
