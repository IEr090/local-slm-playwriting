"""Command line entry point: play-eval prompts | judge | score."""

import argparse
import logging
import os
from pathlib import Path

from play_eval.criterion import Criterion
from play_eval.judge_client import JudgeClient, StubJudgeClient
from play_eval.judge_runner import JudgeRunner
from play_eval.openai_client import DEFAULT_MODEL, DEFAULT_REASONING_EFFORT, OpenAIJudgeClient
from play_eval.prompt_builder import PromptBuilder
from play_eval.report import write_report
from play_eval.run_loader import find_run_dirs, load_play_run
from play_eval.scorer import score_run

logger = logging.getLogger(__name__)

STUB_ANSWER_FOLDER = "judge_stub"
ANSWER_FOLDER_PREFIX = "judge_"
OPENAI_KEY_VARIABLE = "OPENAI_API_KEY"
PROMPT_FOLDER = "judge_prompts"
DEFAULT_REPORT_NAME = "play_eval_report.xlsx"
CLIENT_STUB = "stub"
CLIENT_OPENAI = "openai"


def main(argv: list[str] | None = None) -> int:
    """Run the command line tool and return the exit code."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = _build_parser()
    arguments = parser.parse_args(argv)

    run_dirs = find_run_dirs([Path(path) for path in arguments.paths])
    if len(run_dirs) == 0:
        logger.error("No run folders with play.txt found")
        return 1

    try:
        if arguments.command == "prompts":
            return _command_prompts(run_dirs)
        if arguments.command == "judge":
            return _command_judge(run_dirs, arguments)
        return _command_score(run_dirs, arguments.judge_folder, Path(arguments.output))
    except (ValueError, RuntimeError) as error:
        logger.error("Command failed: %s", error)
        return 1


def _build_parser() -> argparse.ArgumentParser:
    """Describe the three commands and their options."""
    parser = argparse.ArgumentParser(prog="play-eval", description="Judge generated plays.")
    commands = parser.add_subparsers(dest="command", required=True)

    prompts_parser = commands.add_parser("prompts", help="Write the filled prompts for manual use")
    prompts_parser.add_argument("paths", nargs="+", help="Run folders or experiment folders")

    judge_parser = commands.add_parser("judge", help="Ask the judge about every criterion")
    judge_parser.add_argument("paths", nargs="+", help="Run folders or experiment folders")
    judge_parser.add_argument("--client", choices=[CLIENT_STUB, CLIENT_OPENAI], default=CLIENT_STUB)
    judge_parser.add_argument("--model", default=DEFAULT_MODEL, help="Model name for the openai client")
    judge_parser.add_argument("--reasoning-effort", default=DEFAULT_REASONING_EFFORT)
    judge_parser.add_argument(
        "--explain",
        action="store_true",
        help="Ask the judge for a reason for every label (answers go to a separate folder)",
    )
    judge_parser.add_argument(
        "--only",
        nargs="+",
        choices=[criterion.value for criterion in Criterion],
        help="Judge only these criteria",
    )
    judge_parser.add_argument("--tag", default="", help="Suffix for the answer folder, for repeated runs")
    judge_parser.add_argument("--overwrite", action="store_true", help="Ask again even if answers exist")

    score_parser = commands.add_parser("score", help="Compute metrics from saved answers")
    score_parser.add_argument("paths", nargs="+", help="Run folders or experiment folders")
    score_parser.add_argument("--judge-folder", default=ANSWER_FOLDER_PREFIX + DEFAULT_MODEL)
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


def _command_judge(run_dirs: list[Path], arguments: argparse.Namespace) -> int:
    """Run the judge on every run and store its answers.

    Answers of a real model go to judge_<model>, so different judges never
    overwrite each other.
    """
    judge_client = _create_judge_client(arguments.client, arguments.model, arguments.reasoning_effort)
    answer_folder = STUB_ANSWER_FOLDER
    if arguments.client == CLIENT_OPENAI:
        answer_folder = _build_openai_answer_folder(
            arguments.model, arguments.reasoning_effort, arguments.explain, arguments.tag
        )
    criteria = [Criterion(name) for name in arguments.only] if arguments.only else None
    runner = JudgeRunner(judge_client, PromptBuilder(), answer_folder, arguments.explain, criteria)

    has_failures = False
    for run_dir in run_dirs:
        result = runner.judge_run(load_play_run(run_dir), arguments.overwrite)
        if len(result.failed) > 0:
            has_failures = True

    return 1 if has_failures else 0


def _build_openai_answer_folder(model_name: str, reasoning_effort: str, explain: bool = False, tag: str = "") -> str:
    """Return the answer folder name for a model, reasoning effort and prompt variant.

    The default setup keeps the short name judge_<model>. Any other effort and
    the explain variant are added to the name, so runs with different settings
    never overwrite each other.
    """
    folder_name = ANSWER_FOLDER_PREFIX + model_name
    if reasoning_effort != DEFAULT_REASONING_EFFORT:
        folder_name = f"{folder_name}_{reasoning_effort}"
    if explain:
        folder_name = f"{folder_name}_explain"
    if tag:
        folder_name = f"{folder_name}_{tag}"
    return folder_name


def _command_score(run_dirs: list[Path], judge_folder: str, output_path: Path) -> int:
    """Score every run from its saved answers and write the table."""
    rows = []
    for run_dir in run_dirs:
        rows.append(score_run(load_play_run(run_dir), judge_folder))

    write_report(rows, output_path)
    return 0


def _create_judge_client(client_name: str, model_name: str, reasoning_effort: str) -> JudgeClient:
    """Return the judge client with the given name.

    Raises:
        ValueError: If the name is unknown or the OpenAI key is not set.
    """
    if client_name == CLIENT_STUB:
        return StubJudgeClient()

    if client_name == CLIENT_OPENAI:
        api_key = os.environ.get(OPENAI_KEY_VARIABLE, "")
        if api_key == "":
            raise ValueError(f"Environment variable {OPENAI_KEY_VARIABLE} is not set")
        return OpenAIJudgeClient(api_key, model_name, reasoning_effort)

    raise ValueError(f"Unknown judge client {client_name}")
