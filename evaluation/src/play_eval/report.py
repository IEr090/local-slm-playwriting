"""Writes the metric rows into an Excel table."""

import logging
from pathlib import Path

import openpyxl

logger = logging.getLogger(__name__)

SHEET_NAME = "Scores"


def write_report(rows: list[dict[str, object]], output_path: Path) -> None:
    """Write one sheet with a header and one line per run.

    Columns are the union of all row keys, in order of first appearance.
    A run without some metric gets an empty cell.

    Args:
        rows: Rows from the scorer.
        output_path: Target .xlsx file.
    """
    column_names: list[str] = []
    for row in rows:
        for column_name in row:
            if column_name not in column_names:
                column_names.append(column_name)

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = SHEET_NAME
    sheet.append(column_names)

    for row in rows:
        sheet.append([row.get(column_name) for column_name in column_names])

    workbook.save(output_path)
    logger.info("Wrote report path=%s rows=%s columns=%s", output_path, len(rows), len(column_names))
