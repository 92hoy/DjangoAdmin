"""Streaming CSV (Excel UTF-8 BOM) and JSON export helpers for admin querysets."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Iterator
from typing import Any

from django.db.models import QuerySet
from django.http import StreamingHttpResponse

from core.services.audit import MASKED_VALUE, is_masked, serialize_value


class _Echo:
    """Minimal buffer implementing write() for Python's csv.writer streaming."""

    def write(self, value: str) -> str:
        return value


def _extract_attr(obj: Any, field_name: str) -> Any:
    """Resolve simple attributes, dotted relations, or zero-arg callables."""
    current = obj
    for part in field_name.split("."):
        if current is None:
            return ""
        if is_masked(current, part):
            return MASKED_VALUE
        current = getattr(current, part, "")
        if callable(current):
            current = current()
    return serialize_value(current)


FORMULA_INJECTION_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> Any:
    """Neutralize spreadsheet formula injection (CSV/DDE) payloads.

    Prepends a single quote to strings starting with formula control characters
    so Microsoft Excel and Google Sheets treat them strictly as text.
    """
    if value is None:
        return ""
    if (
        isinstance(value, str)
        and value
        and (value[0] in FORMULA_INJECTION_PREFIXES or value.lstrip()[:1] in ("=", "+", "-", "@"))
    ):
        return f"'{value}"
    return value


def export_queryset_to_csv(
    queryset: QuerySet,
    field_names: Iterable[str],
    filename: str = "export.csv",
    max_rows: int = 50000,
) -> StreamingHttpResponse:
    """Stream a queryset as UTF-8 BOM CSV compatible with Microsoft Excel (Korean)."""
    fields = list(field_names)
    writer = csv.writer(_Echo())

    def row_stream() -> Iterator[str]:
        # UTF-8 BOM ensures Excel opens Korean characters cleanly without mojibake
        yield "\ufeff"
        yield writer.writerow([sanitize_csv_cell(f) for f in fields])
        remaining = max_rows
        for obj in queryset.iterator(chunk_size=500):
            if remaining <= 0:
                break
            remaining -= 1
            row = [sanitize_csv_cell(_extract_attr(obj, f)) for f in fields]
            yield writer.writerow(row)

    response = StreamingHttpResponse(row_stream(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def export_queryset_to_json(
    queryset: QuerySet,
    field_names: Iterable[str],
    filename: str = "export.json",
    max_rows: int = 50000,
) -> StreamingHttpResponse:
    """Stream a queryset as a formatted JSON array response."""
    fields = list(field_names)

    def json_stream() -> Iterator[str]:
        yield "[\n"
        first = True
        remaining = max_rows
        for obj in queryset.iterator(chunk_size=500):
            if remaining <= 0:
                break
            remaining -= 1
            payload = {f: _extract_attr(obj, f) for f in fields}
            prefix = "" if first else ",\n"
            first = False
            yield prefix + json.dumps(payload, ensure_ascii=False)
        yield "\n]\n"

    response = StreamingHttpResponse(json_stream(), content_type="application/json; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
