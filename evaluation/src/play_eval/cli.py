"""Command line entry point: play-eval prompts | judge | score."""

import argparse
import logging
from pathlib import Path

from play_eval.criterion import Criterion
from play_eval.judge_client import JudgeClient, StubJudgeClient
from play_eval.judge_runner import JudgeRunner
from play_eval.prompt_builder import PromptBuilder
from play_eval.report import write_report
from play_eval.run_loader import find_run_dirs, load_play_run
from play_eval.scorer import score_run

logger = logging.getLogger(__name__)

REAL_ANSWER_FOLDER = "judge"
STUB_ANSWER_FOLDER = "judge_stub"
PROMPT_FOLDER = "judge_prompts"
DEFAULT_REPORT_NAME = "play_eval_report.xlsx"
CLIENT_STUB = "stub"


def main(argv: list[str] | None = None) -> int:
    """Run the command line tool and return the exit code."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = _build_parser()
    arguments = parser.parse_args(argv)

    run_dirs = find_run_dirs([Path(path) for path in arguments.paths])
    if len(run_dirs) == 0:
        logger.error("No run folders with play.txt found")
        return 1

    if arguments.command == "prompts":
        return _command_prompts(run_dirs)
    if arguments.command == "judge":
        return _command_judge(run_dirs, arguments.client, arguments.overwrite)
    return _command_score(run_dirs, arguments.judge_folder, Path(arguments.output))


def _build_parser() -> argparse.ArgumentParser:
    """Describe the three commands and their options."""
    parser = argparse.ArgumentParser(prog="play-eval", description="Judge generated plays.")
    commands = parser.add_subparsers(dest="command", required=True)

    prompts_parser = commands.add_parser("prompts", help="Write the filled prompts for manual use")
    prompts_parser.add_argument("paths", nargs="+", help="Run folders or experiment folders")

    judge_parser = commands.add_parser("judge", help="Ask the judge about every criterion")
    judge_parser.add_argument("paths", nargs="+", help="Run folders or experiment folders")
    judge_parser.add_argument("--client", choices=[CLIENT_STUB], default=CLIENT_STUB)
    judge_parser.add_argument("--overwrite", action="store_true", help="Ask again even if answers exist")

    score_parser = commands.add_parser("score", help="Compute metrics from saved answers")
    score_parser.add_argument("paths", nargs="+", help="Run folders or experiment folders")
    score_parser.add_argument("--judge-folder", default=REAL_ANSWER_FOLDER)
    score_parser.add_argument("--output", default=DEFAULT_REPORT_NAME)

    return parser


def _command_prompts(run_dirs: list[Path]) -> int:
    """Save the six filled prompts of every run so they can be pasted into a chat."""
    prompt_builder = PromptBuilder()

    for run_dir in run_dirs:
        play_run = load_play_run(run_dir)
        prompt_dir = run_dir / PROMPT_FOLDER
        prompt_dir.mkdir(exist_ok=True)

        for criterion in Criterion:
            prompt_path = prompt_dir / f"{criterion.value}.txt"
            prompt_path.write_text(prompt_builder.build(criterion, play_run), encoding="utf-8")

        logger.info("Wrote prompts run=%s folder=%s", play_run.script_id(), prompt_dir)

    return 0


def _command_judge(run_dirs: list[Path], client_name: str, overwrite: bool) -> int:
    """Run the judge on every run and store its answers."""
    judge_client = _create_judge_client(client_name)
    answer_folder = STUB_ANSWER_FOLDER if client_name == CLIENT_STUB else REAL_ANSWER_FOLDER
    runner = JudgeRunner(judge_client, PromptBuilder(), answer_folder)

    has_failures = False
    for run_dir in run_dirs:
        result = runner.judge_run(load_play_run(run_dir), overwrite)
        if len(result.failed) > 0:
            has_failures = True

    return 1 if has_failures else 0


def _command_score(run_dirs: list[Path], judge_folder: str, output_path: Path) -> int:
    """Score every run from its saved answers and write the table."""
    rows = []
    for run_dir in run_dirs:
        rows.append(score_run(load_play_run(run_dir), judge_folder))

    write_report(rows, output_path)
    return 0


def _create_judge_client(client_name: str) -> JudgeClient:
    """Return the judge client with the given name."""
    if client_name == CLIENT_STUB:
        return StubJudgeClient()
    raise ValueError(f"Unknown judge client {client_name}")
