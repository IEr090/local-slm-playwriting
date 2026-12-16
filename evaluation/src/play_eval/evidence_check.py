"""Checks that the quotes of the judge really exist in the play text."""

import re

MIN_QUOTE_PART_LENGTH = 8
LINE_WINDOW = 2
RATE_DIGITS = 4
ELLIPSIS_PATTERN = re.compile(r"\.\.\.|…")
LINE_PREFIX_PATTERN = re.compile(r"^L\d+\|\s*")
QUOTE_CHARACTERS = " \"'\u201c\u201d\u2018\u2019\u00ab\u00bb"


def check_evidence(issues: list[dict], play_text: str) -> dict[str, float | int | None]:
    """Count how many evidence quotes are found in the play.

    A quote is found near its line if it appears in the stated line or within
    two lines of it. It is found anywhere if it appears in the whole play.
    Quotes with an ellipsis are split into parts and every part must be found.

    Args:
        issues: The issues list from the judge answer.
        play_text: Full text of the play.

    Returns:
        Metric names to values. Rates are None if the judge gave no quotes.
    """
    play_lines = play_text.splitlines()
    whole_text = _normalize(play_text)
    total = 0
    found_near_line = 0
    found_anywhere = 0

    for issue in issues:
        for evidence in issue.get("evidence", []):
            quote = str(evidence.get("quote", ""))
            parts = _quote_parts(quote)
            if len(parts) == 0:
                continue

            total += 1
            line_number = _read_line_number(evidence)
            if _parts_found_near_line(parts, play_lines, line_number):
                found_near_line += 1
            if _parts_found_in_text(parts, whole_text):
                found_anywhere += 1

    return {
        "consistency_evidence_quotes": total,
        "consistency_quotes_near_line_rate": _rate(found_near_line, total),
        "consistency_quotes_anywhere_rate": _rate(found_anywhere, total),
    }


def _normalize(text: str) -> str:
    """Lower-case the text and collapse all white space."""
    return " ".join(text.lower().split())


def _quote_parts(quote: str) -> list[str]:
    """Split a quote at ellipses and keep the parts that are long enough."""
    clean_quote = LINE_PREFIX_PATTERN.sub("", quote.strip())
    parts: list[str] = []

    for raw_part in ELLIPSIS_PATTERN.split(clean_quote):
        part = _normalize(raw_part.strip(QUOTE_CHARACTERS))
        if len(part) >= MIN_QUOTE_PART_LENGTH:
            parts.append(part)

    return parts


def _read_line_number(evidence: dict) -> int:
    """Return the line number of an evidence entry, or 0 if it is not a number."""
    line_value = evidence.get("line", 0)
    if isinstance(line_value, int):
        return line_value
    return 0


def _parts_found_near_line(parts: list[str], play_lines: list[str], line_number: int) -> bool:
    """True if all parts are in the text window around the stated line."""
    if line_number <= 0:
        return False

    first_index = max(line_number - 1 - LINE_WINDOW, 0)
    last_index = min(line_number + LINE_WINDOW, len(play_lines))
    window_text = _normalize(" ".join(play_lines[first_index:last_index]))
    return _parts_found_in_text(parts, window_text)


def _parts_found_in_text(parts: list[str], normalized_text: str) -> bool:
    """True if every part is a substring of the normalized text."""
    for part in parts:
        if part not in normalized_text:
            return False
    return True


def _rate(part: int, whole: int) -> float | None:
    """Return part / whole rounded, or None if whole is zero."""
    if whole == 0:
        return None
    return round(part / whole, RATE_DIGITS)
