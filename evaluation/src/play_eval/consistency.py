"""Internal consistency judge: one question to the LLM, quotes checked by code."""

import json
import logging
from pathlib import Path

from play_eval.evidence_check import check_evidence
from play_eval.judge_client import JudgeClient
from play_eval.json_answer import parse_json_object
from play_eval.play_run import PlayRun

logger = logging.getLogger(__name__)

PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / "internal_consistency_prompt.txt"
REPAIR_INSTRUCTION = (
    "\n\nYour previous answer could not be used: {error}.\n"
    "Answer again with one valid JSON object only, without any other text."
)
CHARACTER_FIELDS = (
    "age",
    "gender",
    "occupation_social_role",
    "personality",
    "biography",
    "dramatic_role",
    "goal",
    "motivation",
    "fear_weakness",
    "internal_conflict",
)


def build_context_text(play_run: PlayRun) -> str:
    """Describe what was known before the play was written: the request and the character cards."""
    lines = ["ORIGINAL REQUEST OF THE USER:", play_run.user_prompt or "(not available)", "", "PLANNED CHARACTERS:"]

    for character in play_run.cast.get("characters", []):
        full_name = f"{character.get('name', '')} {character.get('surname', '')}".strip()
        lines.append(f"- {full_name}")
        for field_name in CHARACTER_FIELDS:
            if character.get(field_name):
                lines.append(f"  {field_name}: {character[field_name]}")
        for relationship in character.get("relationships", []):
            if relationship.get("description"):
                lines.append(f"  relationship: {relationship['description']}")

    return "\n".join(lines)


def number_play_lines(play_text: str) -> str:
    """Prefix every non-empty line with L<n>| where n is its 1-based line index in play.txt."""
    numbered_lines: list[str] = []
    for line_index, line in enumerate(play_text.splitlines(), start=1):
        numbered_lines.append(line if line.strip() == "" else f"L{line_index}| {line}")
    return "\n".join(numbered_lines)


def build_consistency_prompt(play_run: PlayRun, prompt_path: Path = PROMPT_PATH) -> str:
    """Fill the consistency template with the run data (plain replace, the template has JSON braces)."""
    prompt = prompt_path.read_text(encoding="utf-8")
    prompt = prompt.replace("{CONTEXT}", build_context_text(play_run))
    prompt = prompt.replace("{CONTINUATION}", number_play_lines(play_run.play_text))
    prompt = prompt.replace("{MODEL}", play_run.model_name or "unknown")
    return prompt.replace("{SCRIPT_ID}", play_run.script_id())


def judge_consistency(judge_client: JudgeClient, play_run: PlayRun) -> dict:
    """Ask the judge for consistency issues. Repeat once if the answer is not valid JSON.

    Raises:
        ValueError: If the second answer is not valid either.
    """
    prompt = build_consistency_prompt(play_run)
    answer_text = judge_client.complete(prompt)
    try:
        return parse_json_object(answer_text, "issues")
    except ValueError as first_error:
        logger.warning("Bad judge answer, asking again error=%s", first_error)
        return parse_json_object(judge_client.complete(prompt + REPAIR_INSTRUCTION.format(error=first_error)), "issues")


def judge_and_save(judge_client: JudgeClient, play_run: PlayRun, answer_path: Path, overwrite: bool) -> dict:
    """Return the saved answer if it exists, otherwise ask the judge and save it."""
    if answer_path.exists() and not overwrite:
        return json.loads(answer_path.read_text(encoding="utf-8"))

    data = judge_consistency(judge_client, play_run)
    answer_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def summarize_issues(data: dict, play_run: PlayRun) -> dict[str, float | int | None]:
    """Count the issues by kind and check the quotes against play.txt."""
    issues = data.get("issues", [])
    type_counts: dict[str, int] = {}
    for issue in issues:
        type_counts[issue.get("type", "")] = type_counts.get(issue.get("type", ""), 0) + 1

    word_count = len(play_run.play_text.split())
    metrics: dict[str, float | int | None] = {
        "consistency_issues": len(issues),
        "consistency_major": sum(1 for issue in issues if issue.get("severity") == "MAJOR"),
        "consistency_contradictions": type_counts.get("CONTRADICTION", 0) + type_counts.get("KNOWLEDGE_ERROR", 0),
        "consistency_repeats": type_counts.get("REPEATED_REVEAL", 0) + type_counts.get("REPEATED_TEXT", 0),
        "consistency_issues_per_1000_words": round(len(issues) / word_count * 1000, 2) if word_count else None,
    }
    metrics.update(check_evidence(issues, play_run.play_text))
    return metrics
