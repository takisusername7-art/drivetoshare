from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


HEADERS = [
    "#",
    "Filename",
    "Size",
    "Status",
    "Drive folder",
    "Drive link",
    "MIME type",
    "Created (UTC)",
    "Completed (UTC)",
]


def build_files_xlsx(rows: list[dict[str, Any]], output_path: Path) -> Path:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Files"
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:I{max(1, len(rows) + 1)}"

    header_fill = PatternFill("solid", fgColor="1F4E78")
    for column, title in enumerate(HEADERS, start=1):
        cell = sheet.cell(row=1, column=column, value=title)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill

    for index, row in enumerate(rows, start=1):
        link = row.get("drive_web_view_link") or ""
        values = [
            index,
            row.get("filename") or "",
            _format_size(row.get("size_bytes")),
            row.get("status") or "",
            row.get("target_folder_name") or row.get("target_folder_id") or "",
            link,
            row.get("mime_type") or "",
            _format_datetime(row.get("created_at")),
            _format_datetime(row.get("completed_at")),
        ]
        for column, value in enumerate(values, start=1):
            sheet.cell(row=index + 1, column=column, value=value)
        if link:
            link_cell = sheet.cell(row=index + 1, column=6)
            link_cell.hyperlink = link
            link_cell.font = Font(color="0563C1", underline="single")

    widths = {1: 6, 2: 42, 3: 14, 4: 14, 5: 28, 6: 58, 7: 28, 8: 24, 9: 24}
    for column, width in widths.items():
        sheet.column_dimensions[get_column_letter(column)].width = width

    output_path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(output_path)
    return output_path


def _format_datetime(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value or "")


def _format_size(value: Any) -> str:
    if value in (None, "", 0):
        return ""
    size = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.2f} {unit}"
        size /= 1024
    return str(value)
