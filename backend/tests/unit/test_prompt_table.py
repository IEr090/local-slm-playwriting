from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from openpyxl import Workbook

from anton.errors import PromptTableError
from anton.experiments.prompt_table import PromptRow, parse_prompt_rows, read_prompt_table


HEADER = ("prompt", "model", "num_ctx", "temperature", "repeats")


class PromptTableTest(TestCase):
    """Test reading and checking the input table of an experiment."""

    def setUp(self) -> None:
        """Create a temporary folder for the table files."""
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def test_read_prompt_table_valid_table_returns_rows_with_defaults(self) -> None:
        """Read the first sheet, keep the given values and leave empty cells to the defaults."""
        path = Path(self.folder.name) / "prompts.xlsx"
        workbook = Workbook()
        workbook.active.append(HEADER)
        workbook.active.append(("A lighthouse.", "qwen3:8b", 8192, 0.7, 2))
        workbook.active.append(("Two chefs.", None, None, None, None))
        workbook.save(path)

        rows = read_prompt_table(path)

        self.assertEqual(rows, [
            PromptRow(row_number=2, prompt="A lighthouse.", model="qwen3:8b", num_ctx=8192, temperature=0.7, repeats=2),
            PromptRow(row_number=3, prompt="Two chefs.", model=None, num_ctx=None, temperature=None, repeats=1),
        ])

    def test_parse_prompt_rows_without_prompt_column_raises_error(self) -> None:
        """Refuse a table whose header has no prompt column."""
        rows = [("idea", "model"), ("A lighthouse.", None)]

        with self.assertRaises(PromptTableError) as context:
            parse_prompt_rows(rows)

        self.assertEqual(context.exception.problems, ['The table has no "prompt" column in its first row.'])

    def test_parse_prompt_rows_bad_numbers_reports_every_problem_with_row(self) -> None:
        """Report every wrong number of every row before anything runs."""
        rows = [
            HEADER,
            ("A lighthouse.", None, "big", None, None),
            ("Two chefs.", None, None, "hot", 0),
        ]

        with self.assertRaises(PromptTableError) as context:
            parse_prompt_rows(rows)

        self.assertEqual(context.exception.problems, [
            "Row 2: num_ctx must be a whole number, not 'big'.",
            "Row 3: temperature must be a number, not 'hot'.",
            "Row 3: repeats must be at least 1.",
        ])

    def test_parse_prompt_rows_empty_rows_are_skipped(self) -> None:
        """Skip rows without any value and keep the Excel row numbers of the others."""
        rows = [HEADER, (None, None, None, None, None), ("  ", None), ("Two chefs.", None, "4096", "0,5", None)]

        result = parse_prompt_rows(rows)

        self.assertEqual(result, [
            PromptRow(row_number=4, prompt="Two chefs.", model=None, num_ctx=4096, temperature=0.5, repeats=1),
        ])

    def test_parse_prompt_rows_settings_without_prompt_raises_error(self) -> None:
        """Refuse a row that has settings but no prompt."""
        rows = [HEADER, (None, "qwen3:8b", None, None, None)]

        with self.assertRaises(PromptTableError) as context:
            parse_prompt_rows(rows)

        self.assertEqual(context.exception.problems, ["Row 2: the prompt is empty."])
