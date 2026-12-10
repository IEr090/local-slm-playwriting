"""Checks of the play text that need no model."""

import re

SPEAKER_PATTERN = re.compile(r"^([^\W\d_]+(?: [^\W\d_]+)*)(?: \([^)]*\))?:\s*(.*)$")
STAGE_DIRECTION_PATTERN = re.compile(r"\([^)]*\)")
MIN_REPEAT_LENGTH = 15
RATE_DIGITS = 4


def check_play_text(play_text: str) -> dict[str, float | int | None]:
    """Count format and repetition problems in the play text.

    Args:
        play_text: Full text of the play, one speech per line.

    Returns:
        Metric name to value, all names start with rule_.
    """
    speeches = _read_speeches(play_text)
    labels = [label for label, _ in speeches]
    distinct_labels = sorted(set(labels))
    repeated_speeches = _count_repeated_speeches(speeches)
    total_words = len(play_text.split())

    stage_words = 0
    for match in STAGE_DIRECTION_PATTERN.findall(play_text):
        stage_words += len(match.split())

    repeated_rate = None
    if len(speeches) > 0:
        repeated_rate = round(repeated_speeches / len(speeches), RATE_DIGITS)

    stage_share = None
    if total_words > 0:
        stage_share = round(stage_words / total_words, RATE_DIGITS)

    return {
        "rule_words": total_words,
        "rule_speeches": len(speeches),
        "rule_speaker_labels": len(distinct_labels),
        "rule_speaker_label_variants": _count_label_variants(distinct_labels),
        "rule_repeated_speeches": repeated_speeches,
        "rule_repeated_speech_rate": repeated_rate,
        "rule_longest_same_speaker_run": _longest_same_speaker_run(labels),
        "rule_stage_direction_share": stage_share,
    }


def _read_speeches(play_text: str) -> list[tuple[str, str]]:
    """Return (speaker label, spoken text) for every speech line."""
    speeches: list[tuple[str, str]] = []

    for line in play_text.splitlines():
        match = SPEAKER_PATTERN.match(line.strip())
        if match is None:
            continue
        label = match.group(1)
        if not label.isupper():
            continue
        speeches.append((label, match.group(2).strip()))

    return speeches


def _count_repeated_speeches(speeches: list[tuple[str, str]]) -> int:
    """Count speeches whose exact text was already spoken earlier."""
    seen_texts: set[str] = set()
    repeated = 0

    for _, text in speeches:
        if len(text) < MIN_REPEAT_LENGTH:
            continue
        if text in seen_texts:
            repeated += 1
        seen_texts.add(text)

    return repeated


def _count_label_variants(labels: list[str]) -> int:
    """Count labels that are only the short form of another label.

    Example: ПЛАТОН next to ПЛАТОН ИЛЬИН means the speaker name is unstable.
    """
    variants = 0

    for label in labels:
        for other_label in labels:
            if other_label != label and other_label.startswith(label + " "):
                variants += 1
                break

    return variants


def _longest_same_speaker_run(labels: list[str]) -> int:
    """Return the longest series of consecutive speeches of one speaker.

    A very long run means a monologue or narration written as speeches.
    """
    longest = 0
    current = 0
    previous_label = ""

    for label in labels:
        if label == previous_label:
            current += 1
        else:
            current = 1
        previous_label = label
        longest = max(longest, current)

    return longest
