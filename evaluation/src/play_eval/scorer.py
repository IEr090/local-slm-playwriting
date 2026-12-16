"""Builds one table row of metrics for a run."""

import json
import logging

from play_eval.answer_parser import parse_judge_answer
from play_eval.criterion import Criterion
from play_eval.evidence_check import check_evidence
from play_eval.metrics import compute_metrics
from play_eval.play_run import PlayRun
from play_eval.rule_checks import check_play_text

logger = logging.getLogger(__name__)

PROMPT_PREVIEW_LENGTH = 120


def score_run(play_run: PlayRun, answer_folder_name: str) -> dict[str, object]:
    """Compute the rule checks and the judge metrics of one run.

    Criteria without a saved answer are left out of the row.

    Args:
        play_run: The run to score.
        answer_folder_name: Folder inside the run that holds the judge answers.

    Returns:
        Column name to value for one report row.
    """
    row: dict[str, object] = {
        "experiment": play_run.experiment_name,
        "run": play_run.run_name,
        "model": play_run.model_name,
        "judge_folder": answer_folder_name,
        "prompt": play_run.user_prompt[:PROMPT_PREVIEW_LENGTH],
    }
    row.update(check_play_text(play_run.play_text))

    answer_dir = play_run.run_dir / answer_folder_name
    for criterion in Criterion:
        answer_path = answer_dir / criterion.answer_file_name()
        if not answer_path.is_file():
            logger.warning("No judge answer run=%s criterion=%s", play_run.script_id(), criterion.value)
            continue

        data = parse_judge_answer(criterion, answer_path.read_text(encoding="utf-8"))
        row.update(compute_metrics(criterion, data))
        if criterion == Criterion.CONSISTENCY:
            row.update(_consistency_extra_metrics(data, play_run))

    return row


def _consistency_extra_metrics(data: dict, play_run: PlayRun) -> dict[str, float | int | None]:
    """Metrics of the consistency answer that need the play text."""
    metrics = check_evidence(data.get("issues", []), play_run.play_text)
    word_count = len(play_run.play_text.split())
    issue_count = len(data.get("issues", []))
    metrics["consistency_issues_per_1000_words"] = round(issue_count / word_count * 1000, 2) if word_count else None
    return metrics
