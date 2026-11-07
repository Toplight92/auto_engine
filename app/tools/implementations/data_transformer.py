"""Safe local data transformation implementation for Auto Engine."""

from __future__ import annotations

from typing import Any, Dict, Iterable


def _require_dict(data: Any) -> Dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("data must be a dictionary.")
    return data


def _normalize(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(key).strip(): _normalize(item)
            for key, item in value.items()
        }

    if isinstance(value, list):
        return [_normalize(item) for item in value]

    if isinstance(value, tuple):
        return [_normalize(item) for item in value]

    if isinstance(value, str):
        return value.strip()

    return value


def execute_data_transformer(
    *,
    operation: str,
    data: Dict[str, Any],
    fields: Iterable[str] | None = None,
    mapping: Dict[str, str] | None = None,
    required: Iterable[str] | None = None,
) -> Dict[str, Any]:
    """Execute a controlled data transformation operation."""

    source = _require_dict(data)
    operation = str(operation).strip().lower()

    if operation == "normalize":
        return {
            "success": True,
            "operation": operation,
            "data": _normalize(source),
        }

    if operation == "validate":
        required_fields = list(required or [])
        missing = [
            field for field in required_fields
            if field not in source or source[field] is None
        ]
        return {
            "success": not missing,
            "operation": operation,
            "valid": not missing,
            "missing_fields": missing,
            "data": source,
        }

    if operation == "select":
        selected = list(fields or [])
        return {
            "success": True,
            "operation": operation,
            "data": {
                field: source[field]
                for field in selected
                if field in source
            },
        }

    if operation == "rename":
        rename_map = dict(mapping or {})
        result = dict(source)

        for old_name, new_name in rename_map.items():
            if old_name in result:
                result[str(new_name)] = result.pop(old_name)

        return {
            "success": True,
            "operation": operation,
            "data": result,
        }

    if operation == "map":
        field_map = dict(mapping or {})
        return {
            "success": True,
            "operation": operation,
            "data": {
                str(target): source[source_field]
                for target, source_field in field_map.items()
                if source_field in source
            },
        }

    if operation == "merge":
        merge_data = _require_dict(data.get("_merge", {}))
        result = {
            key: value
            for key, value in source.items()
            if key != "_merge"
        }
        result.update(merge_data)

        return {
            "success": True,
            "operation": operation,
            "data": result,
        }

    raise ValueError(
        "Unsupported data transformation operation: "
        f"{operation}"
    )


def register_data_transformer_implementation(executor: Any) -> None:
    """Register the data transformer implementation."""
    executor.register_implementation(
        "data_transformer",
        execute_data_transformer,
    )
