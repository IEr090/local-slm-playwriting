"""Turns the raw text answer of the judge into a checked dict."""

import json

from play_eval.criterion import Criterion

REQUIRED_KEYS: dict[Criterion, list[str]] = {
    Criterion.CHARACTER: ["dialogue_analysis"],
    Criterion.LOGIC: ["facts"],
    Criterion.CONFLICT: ["conflict_handling"],
    Criterion.EMOTION: ["emotional_arc", "complex_emotions"],
    Criterion.DIALOGUE: ["dialogue_analysis"],
    Criterion.NARRATIVE: ["beats"],
    Criterion.CONSISTENCY: ["issues"],
}

JSON_FENCE = "```"


def parse_judge_answer(criterion: Criterion, answer_text: str) -> dict:
    """Parse the answer of the judge and check that the main keys exist.

    Args:
        criterion: The criterion that was judged.
        answer_text: Raw text, plain JSON or JSON inside a markdown fence.

    Returns:
        The parsed answer.

    Raises:
        ValueError: If the text is not a JSON object or a required key is missing.
    """
    json_text = _extract_json_text(answer_text)

    try:
        data = json.loads(json_text)
    except json.JSONDecodeError as error:
        raise ValueError(f"Answer is not valid JSON: {error}") from error

    if not isinstance(data, dict):
        raise ValueError("Answer must be a JSON object")

    for key in REQUIRED_KEYS[criterion]:
        if key not in data:
            raise ValueError(f"Answer has no key {key}")

    return data


def _extract_json_text(answer_text: str) -> str:
    """Cut the JSON object out of the text, ignoring fences and chatter."""
    text = answer_text.strip()
    if text.startswith(JSON_FENCE):
        text = text.removeprefix(JSON_FENCE).removeprefix("json").strip()
        text = text.removesuffix(JSON_FENCE).strip()

    start_index = text.find("{")
    end_index = text.rfind("}")
    if start_index == -1 or end_index == -1 or end_index < start_index:
        raise ValueError("Answer contains no JSON object")

    return text[start_index : end_index + 1]
