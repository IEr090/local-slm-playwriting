"""Command line entry point: play-eval check | compare."""

import argparse
import json
import logging
import os
from pathlib import Path

from play_eval.consistency import judge_and_save, summarize_issues
from play_eval.judge_client import JudgeClient, StubJudgeClient
from play_eval.openai_client import DEFAULT_MODEL, DEFAULT_REASONING_EFFORT, OpenAIJudgeClient
from play_eval.pairwise import judge_pair, summarize
from play_eval.report import write_report
from play_eval.rule_checks import check_play_text
from play_eval.run_loader import find_run_dirs, load_play_run

logger = logging.getLogger(__name__)

OPENAI_KEY_VARIABLE = "OPENAI_API_KEY"
CLIENT_STUB = "stub"
CLIENT_OPENAI = "openai"
DEFAULT_REPORT_NAME = "play_eval_report.xlsx"
PROMPT_PREVIEW_LENGTH = 120


def main(argv: list[str] | None = None) -> int:
    """Run the command line tool and return the exit code."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    arguments = _build_parser().parse_args(argv)

    run_dirs = find_run_dirs([Path(path) for path in arguments.paths])
    if len(run_dirs) == 0:
        logger.error("No run folders with play.txt found")
        return 1

    try:
        judge_client = _create_judge_client(arguments)
        if arguments.command == "check":
            return _command_check(run_dirs, judge_client, arguments)
        return _command_compare(run_dirs, judge_client, arguments)
    except (ValueError, RuntimeError) as error:
        logger.error("Command failed: %s", error)
        return 1


def _build_parser() -> argparse.ArgumentParser:
    """Describe the two commands and their options."""
    parser = argparse.ArgumentParser(prog="play-eval", description="Check and compare generated plays.")
    commands = parser.add_subparsers(dest="command", required=True)

    check_parser = commands.add_parser("check", help="Rule checks and internal consistency, one table row per play")
    check_parser.add_argument("paths", nargs="+", help="Run folders or experiment folders")
    check_parser.add_argument("--output", default=DEFAULT_REPORT_NAME)
    check_parser.add_argument("--overwrite", action="store_true", help="Ask the judge again even if an answer exists")
    _add_judge_options(check_parser)

    compare_parser = commands.add_parser("compare", help="Pairwise judge: which of two plays is better")
    compare_parser.add_argument("paths", nargs=2, help="Exactly two run folders for the same request")
    compare_parser.add_argument("--output", default="pairwise_result.json")
    _add_judge_options(compare_parser)

    return parser


def _add_judge_options(parser: argparse.ArgumentParser) -> None:
    """Add the options that choose the judge."""
    parser.add_argument("--client", choices=[CLIENT_STUB, CLIENT_OPENAI], default=CLIENT_STUB)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--reasoning-effort", default=DEFAULT_REASONING_EFFORT)


def _command_check(run_dirs: list[Path], judge_client: JudgeClient, arguments: argparse.Namespace) -> int:
    """Check every run and write one table. The judge answer is saved next to play.txt."""
    answer_name = _answer_file_name(arguments)
    rows = []
    for run_dir in run_dirs:
        play_run = load_play_run(run_dir)
        data = judge_and_save(judge_client, play_run, run_dir / answer_name, arguments.overwrite)

        row: dict[str, object] = {
            "experiment": play_run.experiment_name,
            "run": play_run.run_name,
            "model": play_run.model_name,
            "prompt": play_run.user_prompt[:PROMPT_PREVIEW_LENGTH],
        }
        row.update(check_play_text(play_run.play_text))
        row.update(summarize_issues(data, play_run))
        rows.append(row)

    write_report(rows, Path(arguments.output))
    return 0


def _command_compare(run_dirs: list[Path], judge_client: JudgeClient, arguments: argparse.Namespace) -> int:
    """Judge two plays against each other in both orders and save the result."""
    if len(run_dirs) != 2:
        raise ValueError("compare needs exactly two run folders")

    first_run, second_run = load_play_run(run_dirs[0]), load_play_run(run_dirs[1])
    result = judge_pair(judge_client, first_run, second_run)
    output = {
        "first": first_run.script_id(),
        "second": second_run.script_id(),
        "winners": result.winners,
        "summary": summarize(result.winners),
        "raw": result.raw,
    }
    Path(arguments.output).write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Pairwise first=%s second=%s summary=%s", output["first"], output["second"], output["summary"])
    return 0


def _answer_file_name(arguments: argparse.Namespace) -> str:
    """Return the file name of the saved judge answer, for example consistency_gpt-6-luna_high.json."""
    if arguments.client == CLIENT_STUB:
        return "consistency_stub.json"
    return f"consistency_{arguments.model}_{arguments.reasoning_effort}.json"


def _create_judge_client(arguments: argparse.Namespace) -> JudgeClient:
    """Return the judge client chosen on the command line.

    Raises:
        ValueError: If the OpenAI key is not set.
    """
    if arguments.client == CLIENT_STUB:
        return StubJudgeClient()

    api_key = os.environ.get(OPENAI_KEY_VARIABLE, "")
    if api_key == "":
        raise ValueError(f"Environment variable {OPENAI_KEY_VARIABLE} is not set")
    return OpenAIJudgeClient(api_key, arguments.model, arguments.reasoning_effort)
