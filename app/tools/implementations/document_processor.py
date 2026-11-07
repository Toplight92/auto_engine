"""Safe local document-processing implementation for Auto Engine."""

from __future__ import annotations

import csv
import io
import json
from typing import Any, Dict


SUPPORTED_FORMATS = {"text", "json", "csv"}
SUPPORTED_OPERATIONS = {"parse", "validate", "transform"}


def _parse_document(content: str, document_format: str) -> Any:
    """Parse supported document content into structured Python data."""

    if not isinstance(content, str):
        raise ValueError("Document content must be a string.")

    document_format = document_format.strip().lower()

    if document_format == "text":
        return content

    if document_format == "json":
        try:
            return json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON document: {exc.msg}") from exc

    if document_format == "csv":
        reader = csv.DictReader(io.StringIO(content))
        return list(reader)

    raise ValueError(f"Unsupported document format: {document_format}")


def execute_document_processor(**kwargs: Any) -> Dict[str, Any]:
    """Process supported document content locally."""

    operation = str(kwargs.get("operation", "parse")).strip().lower()
    document_format = str(kwargs.get("format", "text")).strip().lower()
    content = kwargs.get("content")

    if operation not in SUPPORTED_OPERATIONS:
        raise ValueError(f"Unsupported document operation: {operation}")

    if document_format not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported document format: {document_format}")

    parsed = _parse_document(content, document_format)

    if operation == "parse":
        return {
            "success": True,
            "status": "processed",
            "execution_mode": "local_reference",
            "format": document_format,
            "data": parsed,
        }

    if operation == "validate":
        return {
            "success": True,
            "status": "valid",
            "execution_mode": "local_reference",
            "format": document_format,
            "data": parsed,
        }

    transform = kwargs.get("transform")

    if not isinstance(transform, dict):
        raise ValueError("Transform operation requires a transform dictionary.")

    if not isinstance(parsed, dict):
        raise ValueError(
            "Transform operation currently requires a JSON object document."
        )

    result = dict(parsed)

    for source, target in transform.get("rename", {}).items():
        if source in result:
            result[target] = result.pop(source)

    for field in transform.get("remove", []):
        result.pop(field, None)

    for field, value in transform.get("add", {}).items():
        result[field] = value

    return {
        "success": True,
        "status": "transformed",
        "execution_mode": "local_reference",
        "format": document_format,
        "data": result,
    }


def register_document_processor_implementation(executor: Any) -> None:
    """Register the document processor implementation."""

    executor.register_implementation(
        "document_processor",
        execute_document_processor,
    )
