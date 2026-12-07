from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase, TestCase

from openpyxl import load_workbook

from anton.experiments.experiment_runner import ExperimentRunner, limit_runs, select_run
from anton.experiments.metrics import PipelineStage, RunStatus
from tests.unit.experiment_fakes import FakeEnvironment, PreparedClientFactory, make_run_settings
from tests.unit.fakes import FakePdfRenderer


def make_runner(failing_run_ids: set[str]) -> ExperimentRunner:
    """Create a runner with fake clients, a fixed environment and a fake PDF renderer."""
    return ExperimentRunner(
        client_factory=PreparedClientFactory(failing_run_ids),
        environment_source=FakeEnvironment(),
        pdf_renderer=FakePdfRenderer(),
        thinking=True,
    )


class ExperimentRunnerTest(IsolatedAsyncioTestCase):
    """Test running several plays in a row and saving their results."""

    def setUp(self) -> None:
        """Create a temporary output folder."""
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.output_dir = Path(self.folder.name)

    async def test_run_experiment_failed_run_is_recorded_and_next_run_goes_on(self) -> None:
        """Record the failed run with its stage and error and still write the next play."""
        runner = make_runner({"run_001"})
        runs = [make_run_settings("run_001"), make_run_settings("run_002")]

        results = await runner.run_experiment(runs, self.output_dir, "2026-11-17_10-00-00")

        first, second = results
        self.assertEqual((first.status, first.failed_stage), (RunStatus.FAILED, PipelineStage.CAST))
        self.assertEqual(first.error, "SLMUnavailableError: Ollama is not reachable")
        self.assertEqual((second.status, second.failed_stage), (RunStatus.OK, None))

    async def test_run_experiment_two_runs_writes_summary_and_sheet_per_run(self) -> None:
        """Write results.xlsx with the Summary sheet and one sheet for every run."""
        runner = make_runner(set())
        runs = [make_run_settings("run_001"), make_run_settings("run_002")]

        await runner.run_experiment(runs, self.output_dir, "2026-11-17_10-00-00")

        workbook = load_workbook(self.output_dir / "2026-11-17_10-00-00" / "results.xlsx")
        summary = workbook["Summary"]
        self.assertEqual(workbook.sheetnames, ["Summary", "Run 001", "Run 002"])
        self.assertEqual(summary.max_row, 3)
        self.assertEqual((summary["G2"].value, summary["P2"].value, summary["Q2"].value), ("ok", 3, 6))

    async def test_run_experiment_two_experiments_append_to_same_journal(self) -> None:
        """Keep the rows of the first experiment when the second one appends its runs."""
        await make_runner(set()).run_experiment([make_run_settings("run_001")], self.output_dir, "2026-11-17_10-00-00")
        await make_runner({"run_001"}).run_experiment(
            [make_run_settings("run_001"), make_run_settings("run_002")], self.output_dir, "2026-11-17_11-00-00",
        )

        sheet = load_workbook(self.output_dir / "journal.xlsx")["Runs"]
        rows = []
        for values in sheet.iter_rows(min_row=2, max_col=9, values_only=True):
            rows.append((values[0], values[1], values[2], values[8]))
        self.assertEqual(sheet["A1"].value, "experiment id")
        self.assertEqual(rows, [
            ("2026-11-17_10-00-00", "abc123", "run_001", "ok"),
            ("2026-11-17_11-00-00", "abc123", "run_001", "failed"),
            ("2026-11-17_11-00-00", "abc123", "run_002", "ok"),
        ])


class SelectRunTest(TestCase):
    """Test choosing one run of the plan by its id."""

    def test_select_run_known_id_returns_only_that_run(self) -> None:
        """Keep the chosen run with its id and drop the others."""
        runs = [make_run_settings("run_001"), make_run_settings("run_002"), make_run_settings("run_003")]

        selected = select_run(runs, "run_002")

        self.assertEqual([settings.run_id for settings in selected], ["run_002"])

    def test_select_run_unknown_id_raises_error_with_existing_ids(self) -> None:
        """Refuse an id that is not planned and tell which ids exist."""
        runs = [make_run_settings("run_001"), make_run_settings("run_002")]

        with self.assertRaises(ValueError) as context:
            select_run(runs, "run_009")

        self.assertIn("run_001, run_002", str(context.exception))


class LimitRunsTest(TestCase):
    """Test keeping only the first runs of the plan."""

    def test_limit_runs_count_below_plan_returns_first_runs(self) -> None:
        """Keep the first runs in their order and drop the rest."""
        runs = [make_run_settings("run_001"), make_run_settings("run_002"), make_run_settings("run_003")]

        limited = limit_runs(runs, 2)

        self.assertEqual([settings.run_id for settings in limited], ["run_001", "run_002"])

    def test_limit_runs_count_above_plan_returns_all_runs(self) -> None:
        """Keep every run when the limit is larger than the plan."""
        runs = [make_run_settings("run_001"), make_run_settings("run_002")]

        limited = limit_runs(runs, 10)

        self.assertEqual(len(limited), 2)
