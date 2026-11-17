import logging
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from anton.experiments.metrics import RunResult
from anton.experiments.result_workbook import SUMMARY_COLUMNS, save_workbook, summary_row


logger = logging.getLogger(__name__)

RUNS_SHEET = "Runs"
JOURNAL_COLUMNS = ["experiment id", "git commit"] + SUMMARY_COLUMNS


def append_to_journal(path: Path, experiment_id: str, result: RunResult) -> bool:
    """Append one run to the journal of all experiments; a failure is only logged, the experiment goes on.

    Returns:
        True when the row was saved.
    """
    logger.debug("Appending run to journal path=%s run_id=%s", path, result.settings.run_id)
    try:
        _append_row(path, experiment_id, result)
    except Exception as error:
        # E.g. the journal is open in Excel or broken; results.xlsx of the experiment still holds the run.
        logger.warning("Could not write journal path=%s error=%s", path, error)
        return False
    logger.info("Appended run to journal run_id=%s", result.settings.run_id)
    return True


def _append_row(path: Path, experiment_id: str, result: RunResult) -> None:
    """Open or create the journal, extend its header with new columns and append the run as the last row."""
    workbook = _open_journal(path)
    sheet = workbook[RUNS_SHEET]
    header = _extend_header(sheet)

    row = summary_row(result)
    row["experiment id"] = experiment_id
    row["git commit"] = result.environment.git_commit

    values = []
    for column in header:
        values.append(row.get(column))
    sheet.append(values)
    save_workbook(workbook, path)


def _open_journal(path: Path) -> Workbook:
    """Return the saved journal, or a new one with only the header."""
    if path.exists():
        workbook = load_workbook(path)
        if RUNS_SHEET not in workbook.sheetnames:
            workbook.create_sheet(RUNS_SHEET)
        return workbook

    workbook = Workbook()
    workbook.active.title = RUNS_SHEET
    return workbook


def _extend_header(sheet: Worksheet) -> list[str]:
    """Add the columns the header lacks at its end, so the old rows keep their order; return the whole header."""
    header = []
    for cell in sheet[1]:
        if cell.value is not None:
            header.append(str(cell.value))

    for column in JOURNAL_COLUMNS:
        if column in header:
            continue
        header.append(column)
        sheet.cell(row=1, column=len(header), value=column)
    return header
