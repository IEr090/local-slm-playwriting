"""Reads the JSON object out of a raw judge answer."""

import json

JSON_FENCE = "```"


def parse_json_object(answer_text: str, required_key: str) -> dict:
    """Parse the answer of the judge and check that the main key exists.

    Args:
        answer_text: Raw text, plain JSON or JSON inside a markdown fence.
        required_key: Key that the object must contain.

    Returns:
        The parsed object.

    Raises:
        ValueError: If the text is not a JSON object or the key is missing.
    """
    text = answer_text.strip()
    if text.startswith(JSON_FENCE):
        text = text.removeprefix(JSON_FENCE).removeprefix("json").strip()
        text = text.removesuffix(JSON_FENCE).strip()

    start_index = text.find("{")
    end_index = text.rfind("}")
    if start_index == -1 or end_index == -1 or end_index < start_index:
        raise ValueError("Answer contains no JSON object")

    try:
        data = json.loads(text[start_index : end_index + 1])
    except json.JSONDecodeError as error:
        raise ValueError(f"Answer is not valid JSON: {error}") from error

    if not isinstance(data, dict):
        raise ValueError("Answer must be a JSON object")
    if required_key not in data:
        raise ValueError(f"Answer has no key {required_key}")
    return data
