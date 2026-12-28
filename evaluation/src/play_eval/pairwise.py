"""Pairwise judging: which of two plays for the same request is better."""

import json
import logging
from dataclasses import dataclass

from play_eval.consistency import build_context_text
from play_eval.judge_client import JudgeClient
from play_eval.play_run import PlayRun

logger = logging.getLogger(__name__)

PAIRWISE_CRITERIA = (
    "prompt_adherence",
    "plot",
    "character_development",
    "dialogue",
    "internal_consistency",
    "overall",
)
VALID_WINNERS = ("A", "B", "TIE")

PAIRWISE_PROMPT = """You are an experienced dramaturg. Two stage plays were written for the same request. Decide which play is better, separately for each criterion.

Criteria:
- prompt_adherence: does the play do what the request asks (setting, characters, theme, length)?
- plot: is there a clear, escalating story with a satisfying turn and ending?
- character_development: do characters have distinct voices and a motivated change?
- dialogue: is the speech natural, specific, with subtext, without repetition and narration spoken as dialogue?
- internal_consistency: are facts, relations and who-knows-what consistent, without repeated reveals or repeated text?
- overall: which play would you rather see on stage?

Rules:
- Judge the quality of the play, not the length. A longer play is not better by itself.
- Give a TIE only if you really cannot separate them.
- For each criterion give a winner and one short reason that quotes the text.

Answer with one valid JSON object only:
{"results": {"prompt_adherence": {"winner": "A|B|TIE", "reason": "..."}, "plot": {...}, "character_development": {...}, "dialogue": {...}, "internal_consistency": {...}, "overall": {...}}}

REQUEST OF THE USER AND CHARACTERS:
{CONTEXT}

=== PLAY A ===
{PLAY_A}

=== PLAY B ===
{PLAY_B}
"""


@dataclass
class PairwiseResult:
    """Outcome of one pair, judged in both orders.

    Attributes:
        winners: Per criterion, "first", "second" or "tie" after combining both orders.
        raw: The two raw answers: order "AB" (first=A) and order "BA" (first=B).
    """

    winners: dict[str, str]
    raw: dict[str, dict]


def judge_pair(judge_client: JudgeClient, first_run: PlayRun, second_run: PlayRun) -> PairwiseResult:
    """Ask the judge twice, with swapped positions, and combine the answers.

    A criterion has a winner only if both orders agree. If the judge prefers
    the play in position A in both orders, that is position bias, and the
    criterion is a tie.

    Args:
        judge_client: Client that answers prompts.
        first_run: First play.
        second_run: Second play. Both must answer the same request.

    Returns:
        Combined winners and the raw answers.
    """
    context = build_context_text(first_run)
    answer_ab = _ask_order(judge_client, context, first_run, second_run)
    answer_ba = _ask_order(judge_client, context, second_run, first_run)

    winners: dict[str, str] = {}
    for criterion_name in PAIRWISE_CRITERIA:
        in_ab = _winner_of(answer_ab, criterion_name)
        in_ba = _swap(_winner_of(answer_ba, criterion_name))
        winners[criterion_name] = _combine(in_ab, in_ba)

    return PairwiseResult(winners=winners, raw={"AB": answer_ab, "BA": answer_ba})


def summarize(winners: dict[str, str]) -> dict[str, int]:
    """Count first, second and tie over all criteria."""
    return {name: list(winners.values()).count(name) for name in ("first", "second", "tie")}


def _ask_order(judge_client: JudgeClient, context: str, play_a: PlayRun, play_b: PlayRun) -> dict:
    """Build the prompt for one order, ask, retry once, return the parsed dict."""
    prompt = (
        PAIRWISE_PROMPT.replace("{CONTEXT}", context)
        .replace("{PLAY_A}", play_a.play_text)
        .replace("{PLAY_B}", play_b.play_text)
    )
    answer_text = judge_client.complete(prompt)
    try:
        return _parse_results(answer_text)
    except ValueError as error:
        logger.warning("Bad pairwise answer, asking again error=%s", error)
        retry = prompt + f"\n\nYour previous answer could not be used: {error}. Answer with one valid JSON object only."
        return _parse_results(judge_client.complete(retry))


def _parse_results(answer_text: str) -> dict:
    """Parse the JSON and check that every criterion has a valid winner."""
    start, end = answer_text.find("{"), answer_text.rfind("}")
    if start == -1 or end < start:
        raise ValueError("Answer contains no JSON object")
    try:
        data = json.loads(answer_text[start : end + 1])
    except json.JSONDecodeError as error:
        raise ValueError(f"Answer is not valid JSON: {error}") from error

    results = data.get("results")
    if not isinstance(results, dict):
        raise ValueError("Answer has no key results")
    for criterion_name in PAIRWISE_CRITERIA:
        winner = str(results.get(criterion_name, {}).get("winner", "")).upper()
        if winner not in VALID_WINNERS:
            raise ValueError(f"Criterion {criterion_name} has no valid winner")
    return data


def _winner_of(answer: dict, criterion_name: str) -> str:
    """Return A, B or TIE for one criterion."""
    return str(answer["results"][criterion_name]["winner"]).upper()


def _swap(winner: str) -> str:
    """Translate a winner of the swapped order back to the original positions."""
    return {"A": "B", "B": "A"}.get(winner, "TIE")


def _combine(in_ab: str, in_ba: str) -> str:
    """Return first, second or tie from the two orders."""
    if in_ab == in_ba == "A":
        return "first"
    if in_ab == in_ba == "B":
        return "second"
    return "tie"
