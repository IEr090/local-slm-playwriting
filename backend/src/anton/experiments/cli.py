import argparse
import asyncio
import logging
import sys
from pathlib import Path

from anton.errors import PromptTableError
from anton.experiments.environment import LocalEnvironment
from anton.experiments.experiment_runner import (
    JOURNAL_FILE,
    RESULTS_FILE,
    ExperimentRunner,
    OllamaClientFactory,
    limit_runs,
    new_experiment_id,
    plan_runs,
    select_run,
)
from anton.experiments.prompt_table import read_prompt_table
from anton.infrastructure.config import Settings
from anton.infrastructure.pdf import TypstRenderer


logger = logging.getLogger(__name__)

# The progress lines come from the loggers of this package.
EXPERIMENTS_LOGGER = "anton.experiments"
DEFAULT_OUTPUT_DIR = Path("experiments/output")
EXIT_INVALID_TABLE = 2
# The usual exit code of a program stopped with Ctrl+C.
EXIT_INTERRUPTED = 130


def main() -> None:
    """Read the input table, run every play of it and print where the results are."""
    arguments = _parse_arguments()
    _configure_logging()

    try:
        rows = read_prompt_table(arguments.prompts)
    except PromptTableError as error:
        logger.error("The input table cannot be run:")
        for problem in error.problems:
            logger.error("  %s", problem)
        sys.exit(EXIT_INVALID_TABLE)

    settings = Settings()
    runs = plan_runs(rows, settings)
    if arguments.run_id is not None:
        try:
            runs = select_run(runs, arguments.run_id)
        except ValueError as error:
            logger.error("%s", error)
            sys.exit(EXIT_INVALID_TABLE)
    if arguments.limit is not None:
        runs = limit_runs(runs, arguments.limit)
    output_dir: Path = arguments.output_dir
    experiment_id = new_experiment_id()
    runner = ExperimentRunner(
        client_factory=OllamaClientFactory(settings.thinking),
        environment_source=LocalEnvironment(),
        pdf_renderer=TypstRenderer(),
        thinking=settings.thinking,
    )

    try:
        asyncio.run(runner.run_experiment(runs, output_dir, experiment_id))
    except KeyboardInterrupt:
        logger.warning("Experiment stopped by the user; finished runs are saved")
        _print_paths(output_dir, experiment_id)
        sys.exit(EXIT_INTERRUPTED)
    _print_paths(output_dir, experiment_id)


def _parse_arguments() -> argparse.Namespace:
    """Read the path of the input table and the output folder from the command line."""
    parser = argparse.ArgumentParser(
        prog="anton-experiment",
        description="Generate whole plays from the prompts of an .xlsx table and record metrics of every run.",
    )
    parser.add_argument("prompts", type=Path, help="The input table, e.g. experiments/input/prompts.xlsx.")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--run-id",
        default=None,
        help="Run only this one run of the table, e.g. run_003 (ids are numbered by the order of the runs).",
    )
    selection.add_argument(
        "--limit",
        type=_positive_integer,
        default=None,
        help="Run only the first N runs of the table, e.g. 3.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Where the experiment folder and journal.xlsx are written (default: experiments/output).",
    )
    return parser.parse_args()


def _positive_integer(text: str) -> int:
    """Read a whole number of at least 1 from the command line."""
    try:
        number = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number.")
    if number < 1:
        raise argparse.ArgumentTypeError("The number must be at least 1.")
    return number


def _configure_logging() -> None:
    """Show the progress lines of the experiment and only the warnings of the application."""
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger(EXPERIMENTS_LOGGER).setLevel(logging.INFO)


def _print_paths(output_dir: Path, experiment_id: str) -> None:
    """Print where the results of the experiment and the journal are."""
    logger.info("Results: %s", output_dir / experiment_id / RESULTS_FILE)
    logger.info("Journal: %s", output_dir / JOURNAL_FILE)
