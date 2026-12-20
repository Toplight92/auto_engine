"""Bounded, dependency-free ingestion for tabular CSV and JSON datasets."""

from __future__ import annotations

import csv
import io
import json
import math
import re
from typing import Any


DEFAULT_MAX_BYTES = 10 * 1024 * 1024
DEFAULT_MAX_ROWS = 100_000


def _decode_content(content: str | bytes, max_bytes: int) -> str:
    if not isinstance(content, (str, bytes)):
        raise ValueError("Dataset content must be text or UTF-8 bytes.")
    if isinstance(content, bytes):
        raw = content
        if len(raw) > max_bytes:
            raise ValueError(f"Dataset exceeds the {max_bytes}-byte size limit.")
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("Dataset must use UTF-8 encoding.") from exc

    if len(content.encode("utf-8")) > max_bytes:
        raise ValueError(f"Dataset exceeds the {max_bytes}-byte size limit.")
    return content.lstrip("\ufeff")


def _validate_limits(max_bytes: int, max_rows: int) -> None:
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
        raise ValueError("max_bytes must be a positive integer.")
    if isinstance(max_rows, bool) or not isinstance(max_rows, int) or max_rows <= 0:
        raise ValueError("max_rows must be a positive integer.")


def _coerce_csv_value(value: str | None, *, preserve_as_text: bool = False) -> Any:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if preserve_as_text:
        return value
    lowered = value.casefold()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if re.fullmatch(r"-?(0|[1-9][0-9]*)", value):
        try:
            return int(value)
        except ValueError:
            return value
    if re.fullmatch(r"-?(?:[0-9]+\.[0-9]*|[0-9]*\.[0-9]+)(?:[eE][+-]?[0-9]+)?", value):
        try:
            number = float(value)
            return number if math.isfinite(number) else value
        except ValueError:
            return value
    return value


def load_csv_records(
    content: str | bytes,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    max_rows: int = DEFAULT_MAX_ROWS,
) -> list[dict[str, Any]]:
    """Parse CSV text into records with bounded size and row count.

    Empty cells become None; ordinary integers, finite decimals and booleans
    are converted to native Python values. Identifiers with leading zeroes
    remain strings so values such as postal codes are not silently changed.
    """
    _validate_limits(max_bytes, max_rows)
    text = _decode_content(content, max_bytes)
    if not text.strip():
        raise ValueError("CSV dataset is empty.")

    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        if reader.fieldnames is None:
            raise ValueError("CSV dataset must contain a header row.")
        headers = [name.strip() if isinstance(name, str) else "" for name in reader.fieldnames]
        if any(not name for name in headers):
            raise ValueError("CSV headers must be non-empty.")
        if len(set(headers)) != len(headers):
            raise ValueError("CSV headers must be unique after trimming whitespace.")

        records = []
        for row in reader:
            if None in row:
                raise ValueError("CSV row contains more values than the header.")
            records.append(row)
            if len(records) > max_rows:
                raise ValueError(f"CSV dataset exceeds the {max_rows}-row limit.")

        # Identifier-like columns must remain text even when their values look
        # numeric. Converting postal codes or account codes to integers can
        # destroy leading zeroes and corrupt joins with other datasets.
        identifier_pattern = re.compile(
            r"(?:^|[_\\s-])(id|code|postal|zip)(?:$|[_\\s-])",
            re.IGNORECASE,
        )
        preserve_text = {
            original
            for original, normalized in zip(reader.fieldnames, headers)
            if normalized.casefold() in {"id", "code", "postal", "zip"}
            or identifier_pattern.search(normalized)
        }

        converted = []
        for row in records:
            converted.append({
                normalized: _coerce_csv_value(
                    row.get(original),
                    preserve_as_text=original in preserve_text,
                )
                for original, normalized in zip(reader.fieldnames, headers)
            })
        return converted
    except csv.Error as exc:
        raise ValueError(f"Invalid CSV dataset: {exc}") from exc


def load_json_records(
    content: str | bytes,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    max_rows: int = DEFAULT_MAX_ROWS,
) -> list[dict[str, Any]]:
    """Parse a JSON array of objects into bounded tabular records."""
    _validate_limits(max_bytes, max_rows)
    text = _decode_content(content, max_bytes)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON dataset: {exc.msg}.") from exc

    if not isinstance(payload, list):
        raise ValueError("JSON dataset must be an array of objects.")
    if len(payload) > max_rows:
        raise ValueError(f"JSON dataset exceeds the {max_rows}-row limit.")
    if not all(isinstance(row, dict) for row in payload):
        raise ValueError("Every JSON dataset row must be an object.")
    return payload

def load_xlsx_records(
    content: bytes,
    *,
    sheet_name: str | None = None,
    max_bytes: int = DEFAULT_MAX_BYTES,
    max_rows: int = DEFAULT_MAX_ROWS,
    max_columns: int = 500,
) -> list[dict[str, Any]]:
    """Read a bounded XLSX worksheet using the optional openpyxl adapter.

    Formula cells are read from their cached values only; formulas are never
    evaluated. Excel number formats consisting only of zero placeholders are
    preserved as text so identifiers such as 00123 remain intact.
    """
    _validate_limits(max_bytes, max_rows)
    if isinstance(max_columns, bool) or not isinstance(max_columns, int) or max_columns <= 0:
        raise ValueError("max_columns must be a positive integer.")
    if not isinstance(content, bytes):
        raise ValueError("XLSX dataset content must be bytes.")
    if len(content) > max_bytes:
        raise ValueError(f"Dataset exceeds the {max_bytes}-byte size limit.")

    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ValueError(
            "XLSX support is not installed. Install requirements-analytics.txt."
        ) from exc

    try:
        workbook = load_workbook(
            io.BytesIO(content),
            read_only=True,
            data_only=True,
            keep_links=False,
        )
    except Exception as exc:
        raise ValueError("Invalid or unsupported XLSX workbook.") from exc

    try:
        if sheet_name is None:
            worksheet = workbook.active
        elif sheet_name in workbook.sheetnames:
            worksheet = workbook[sheet_name]
        else:
            raise ValueError(f"Worksheet not found: {sheet_name}")

        if worksheet.max_column and worksheet.max_column > max_columns:
            raise ValueError(
                f"Worksheet exceeds the {max_columns}-column limit."
            )
        if worksheet.max_row and worksheet.max_row - 1 > max_rows:
            raise ValueError(f"XLSX dataset exceeds the {max_rows}-row limit.")

        rows = worksheet.iter_rows()
        header_cells = next(rows, None)
        if not header_cells:
            raise ValueError("XLSX worksheet must contain a header row.")
        headers = [
            str(cell.value).strip() if cell.value is not None else ""
            for cell in header_cells
        ]
        if any(not header for header in headers):
            raise ValueError("XLSX headers must be non-empty.")
        if len(set(headers)) != len(headers):
            raise ValueError("XLSX headers must be unique after trimming whitespace.")

        identifier_pattern = re.compile(
            r"(?:^|[_\\s-])(id|code|postal|zip)(?:$|[_\\s-])",
            re.IGNORECASE,
        )
        records = []
        for row in rows:
            values = list(row[:len(headers)])
            if not any(cell.value is not None for cell in values):
                continue
            record = {}
            for header, cell in zip(headers, values):
                value = cell.value
                if isinstance(value, str):
                    value = value.strip() or None
                elif value is not None and isinstance(value, (int, float)):
                    number_format = str(cell.number_format or "")
                    if (
                        isinstance(value, int)
                        and re.fullmatch(r"0+", number_format)
                    ):
                        value = str(value).zfill(len(number_format))
                if identifier_pattern.search(header) and value is not None:
                    value = str(value)
                record[header] = value
            records.append(record)
            if len(records) > max_rows:
                raise ValueError(f"XLSX dataset exceeds the {max_rows}-row limit.")
        return records
    finally:
        workbook.close()

