"""Safe, machine-readable reporting for analytics executions."""

from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any


_RAW_DATA_KEYS = {"data", "rows", "records"}


def _json_default(value: Any):
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (set, frozenset, tuple)):
        return list(value)
    return repr(value)


def _summary_only(value: Any):
    """Remove row-level payloads while retaining analytical metrics."""
    if isinstance(value, dict):
        return {
            key: _summary_only(item)
            for key, item in value.items()
            if str(key).casefold() not in _RAW_DATA_KEYS
        }
    if isinstance(value, list):
        return [_summary_only(item) for item in value]
    if isinstance(value, tuple):
        return [_summary_only(item) for item in value]
    return value


def build_analysis_report(
    goal: str,
    execution_result,
    *,
    source_row_count: int | None = None,
) -> dict[str, Any]:
    """Build a shareable report without embedding source or transformed rows."""
    if not isinstance(goal, str) or not goal.strip():
        raise ValueError("Report goal must be a non-empty string.")
    if not getattr(execution_result, "success", False):
        raise ValueError("Cannot build a completed report from a failed analysis.")
    if source_row_count is not None and (
        isinstance(source_row_count, bool)
        or not isinstance(source_row_count, int)
        or source_row_count < 0
    ):
        raise ValueError("source_row_count must be a non-negative integer.")

    steps = []
    for item in execution_result.results:
        if not isinstance(item, dict) or not isinstance(item.get("operation"), str):
            raise ValueError("Analysis results contain an invalid step.")
        steps.append({
            "operation": item["operation"],
            "result": _summary_only(item.get("result")),
        })

    return {
        "schema_version": 1,
        "status": "completed",
        "goal": goal.strip(),
        "generated_at": datetime.now().astimezone().isoformat(),
        "source_row_count": source_row_count,
        "completed_step_count": len(steps),
        "steps": steps,
    }


def export_analysis_report(report: dict[str, Any], *, format: str = "json") -> str:
    """Serialize a report as JSON. Unknown formats are rejected explicitly."""
    if format.casefold() != "json":
        raise ValueError("Supported analysis report format is 'json'.")
    if not isinstance(report, dict):
        raise ValueError("report must be a dictionary.")
    return json.dumps(
        report,
        ensure_ascii=False,
        indent=2,
        default=_json_default,
    )


def export_records_csv(records: list[dict[str, Any]]) -> str:
    """Export tabular records with spreadsheet-formula injection protection."""
    if not isinstance(records, list) or not all(
        isinstance(row, dict) for row in records
    ):
        raise ValueError("records must be a list of dictionaries.")
    if not records:
        return ""

    fields = []
    for row in records:
        for field in row:
            if not isinstance(field, str) or not field.strip():
                raise ValueError("CSV field names must be non-empty strings.")
            if field not in fields:
                fields.append(field)
    if len(fields) > 500:
        raise ValueError("CSV export exceeds the 500-column limit.")

    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="raise")
    writer.writeheader()
    for row in records:
        safe_row = {}
        for field in fields:
            value = row.get(field)
            if isinstance(value, (dict, list, tuple)):
                value = json.dumps(value, ensure_ascii=False, default=_json_default)
            elif value is not None and not isinstance(value, (str, int, float, bool)):
                value = _json_default(value)
            if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                value = "'" + value
            safe_row[field] = value
        writer.writerow(safe_row)
    return output.getvalue()
