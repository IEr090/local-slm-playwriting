import logging
import re
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

from anton.errors import PromptTableError


logger = logging.getLogger(__name__)

PROMPT_COLUMN = "prompt"
MODEL_COLUMN = "model"
NUM_CTX_COLUMN = "num_ctx"
TEMPERATURE_COLUMN = "temperature"
REPEATS_COLUMN = "repeats"
DEFAULT_REPEATS = 1
INTEGER_TEXT = re.compile(r"^\d+$")
NUMBER_TEXT = re.compile(r"^-?\d+(\.\d+)?$")


@dataclass
class PromptRow:
    """Represent one row of the input table; None means the default of the settings or of the model."""

    row_number: int
    prompt: str
    model: str | None
    num_ctx: int | None
    temperature: float | None
    repeats: int


def read_prompt_table(path: Path) -> list[PromptRow]:
    """Read the first sheet of the input table and check every row before anything is generated.

    Raises:
        PromptTableError: With every problem of the table and its row numbers.
    """
    logger.debug("Reading prompt table path=%s", path)
    if not path.is_file():
        logger.warning("Prompt table is missing path=%s", path)
        raise PromptTableError([f"The file {path} does not exist."])

    workbook = load_workbook(path, read_only=True, data_only=True)
    sheet = workbook.worksheets[0]
    rows = []
    for values in sheet.iter_rows(values_only=True):
        rows.append(values)
    workbook.close()
    return parse_prompt_rows(rows)


def parse_prompt_rows(rows: list[tuple]) -> list[PromptRow]:
    """Turn the rows of the table, the header first, into prompt rows; empty rows are skipped.

    Raises:
        PromptTableError: With every problem of the table and its row numbers.
    """
    if not rows:
        logger.warning("Prompt table is empty")
        raise PromptTableError(["The table is empty."])

    columns = _column_indexes(rows[0])
    if PROMPT_COLUMN not in columns:
        logger.warning("Prompt table has no prompt column")
        raise PromptTableError(['The table has no "prompt" column in its first row.'])

    problems: list[str] = []
    prompt_rows = []
    # Row 1 is the header, so the data starts at row 2 as Excel numbers it.
    for row_number, values in enumerate(rows[1:], start=2):
        if _is_empty(values):
            continue
        prompt_row = _parse_row(row_number, values, columns, problems)
        if prompt_row is not None:
            prompt_rows.append(prompt_row)

    if not problems and not prompt_rows:
        problems.append("The table has no prompts.")
    if problems:
        logger.warning("Prompt table has problems problem_count=%s", len(problems))
        raise PromptTableError(problems)
    return prompt_rows


def _column_indexes(header: tuple) -> dict[str, int]:
    """Return the position of every named column of the header, by its name in lower case."""
    columns = {}
    for index, value in enumerate(header):
        name = _text(value)
        if name is None:
            continue
        columns[name.lower()] = index
    return columns


def _parse_row(row_number: int, values: tuple, columns: dict[str, int], problems: list[str]) -> PromptRow | None:
    """Read one row; its problems are added to the list and then no row is returned."""
    problem_count = len(problems)

    prompt = _text(_cell(values, columns, PROMPT_COLUMN))
    if prompt is None:
        problems.append(f"Row {row_number}: the prompt is empty.")
    model = _text(_cell(values, columns, MODEL_COLUMN))
    num_ctx = _integer(_cell(values, columns, NUM_CTX_COLUMN), NUM_CTX_COLUMN, row_number, problems)
    temperature = _number(_cell(values, columns, TEMPERATURE_COLUMN), TEMPERATURE_COLUMN, row_number, problems)
    repeats = _integer(_cell(values, columns, REPEATS_COLUMN), REPEATS_COLUMN, row_number, problems)

    if num_ctx is not None and num_ctx < 1:
        problems.append(f"Row {row_number}: num_ctx must be positive.")
    if temperature is not None and temperature < 0:
        problems.append(f"Row {row_number}: temperature must not be negative.")
    if repeats is not None and repeats < 1:
        problems.append(f"Row {row_number}: repeats must be at least 1.")

    if len(problems) > problem_count or prompt is None:
        return None
    return PromptRow(
        row_number=row_number,
        prompt=prompt,
        model=model,
        num_ctx=num_ctx,
        temperature=temperature,
        repeats=repeats if repeats is not None else DEFAULT_REPEATS,
    )


def _cell(values: tuple, columns: dict[str, int], name: str) -> object:
    """Return the value of the named column in the row; None when the table has no such column."""
    index = columns.get(name)
    if index is None or index >= len(values):
        return None
    return values[index]


def _is_empty(values: tuple) -> bool:
    """Tell whether no cell of the row holds anything."""
    for value in values:
        if _text(value) is not None:
            return False
    return True


def _text(value: object) -> str | None:
    """Return the cell as stripped text; None for an empty cell."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return text


def _integer(value: object, column: str, row_number: int, problems: list[str]) -> int | None:
    """Read a whole number from a cell; None for an empty cell, a problem for anything else."""
    if isinstance(value, bool):
        problems.append(f"Row {row_number}: {column} must be a whole number.")
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)

    text = _text(value)
    if text is None:
        return None
    if INTEGER_TEXT.match(text) is None:
        problems.append(f"Row {row_number}: {column} must be a whole number, not {text!r}.")
        return None
    return int(text)


def _number(value: object, column: str, row_number: int, problems: list[str]) -> float | None:
    """Read a number from a cell, a decimal comma included; None for an empty cell, a problem for anything else."""
    if isinstance(value, bool):
        problems.append(f"Row {row_number}: {column} must be a number.")
        return None
    if isinstance(value, int | float):
        return float(value)

    text = _text(value)
    if text is None:
        return None
    normalized = text.replace(",", ".")
    if NUMBER_TEXT.match(normalized) is None:
        problems.append(f"Row {row_number}: {column} must be a number, not {text!r}.")
        return None
    return float(normalized)
