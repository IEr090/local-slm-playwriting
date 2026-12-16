"""Turns the labels of the judge into numbers.

The judge only labels; every number here is counted by plain code from those
labels, so the metrics can be recomputed for free at any time. The rates are
simple shares of labels. They follow the metric names of DramaBench but are
defined here, not copied from the paper.
"""

from play_eval.criterion import Criterion

RATE_DIGITS = 4

CONFLICT_WEIGHTS: dict[str, int] = {
    "ESCALATION": 2,
    "TWIST": 2,
    "PAUSE": 1,
    "RESOLUTION": 0,
    "DROPPED": -5,
}


def compute_metrics(criterion: Criterion, data: dict) -> dict[str, float | int | None]:
    """Compute the metrics of one criterion from the parsed judge answer.

    Args:
        criterion: The judged dimension.
        data: Parsed judge answer.

    Returns:
        Metric name to value. A value is None if it cannot be computed.
    """
    if criterion == Criterion.CHARACTER:
        return _character_metrics(data)
    if criterion == Criterion.LOGIC:
        return _logic_metrics(data)
    if criterion == Criterion.CONFLICT:
        return _conflict_metrics(data)
    if criterion == Criterion.EMOTION:
        return _emotion_metrics(data)
    if criterion == Criterion.DIALOGUE:
        return _dialogue_metrics(data)
    if criterion == Criterion.CONSISTENCY:
        return _consistency_metrics(data)
    return _narrative_metrics(data)


def _count_labels(items: list[dict], key: str) -> dict[str, int]:
    """Count how often each value of key occurs, in upper case."""
    counts: dict[str, int] = {}
    for item in items:
        label = str(item.get(key, "")).upper()
        counts[label] = counts.get(label, 0) + 1
    return counts


def _safe_rate(part: int, whole: int) -> float | None:
    """Return part / whole rounded, or None if whole is zero."""
    if whole == 0:
        return None
    return round(part / whole, RATE_DIGITS)


def _character_metrics(data: dict) -> dict[str, float | int | None]:
    """Share of dialogue lines labeled out of character."""
    lines = data.get("dialogue_analysis", [])
    counts = _count_labels(lines, "classification")
    out_of_character = counts.get("OOC", 0)
    return {
        "character_lines": len(lines),
        "character_ooc_lines": out_of_character,
        "character_ooc_rate": _safe_rate(out_of_character, len(lines)),
    }


def _logic_metrics(data: dict) -> dict[str, float | int | None]:
    """Share of checked facts that the play contradicts."""
    facts = data.get("facts", [])
    counts = _count_labels(facts, "status")
    violated = counts.get("VIOLATED", 0)
    maintained = counts.get("MAINTAINED", 0)
    return {
        "logic_facts": len(facts),
        "logic_violated": violated,
        "logic_break_rate": _safe_rate(violated, violated + maintained),
    }


def _conflict_metrics(data: dict) -> dict[str, float | int | None]:
    """Weighted score of how the central conflict is handled."""
    handling = data.get("conflict_handling", {})
    classification = str(handling.get("classification", "")).upper()
    score = CONFLICT_WEIGHTS.get(classification)
    return {
        "conflict_score": score,
        "conflict_dropped": 1 if classification == "DROPPED" else 0,
    }


def _emotion_metrics(data: dict) -> dict[str, float | int | None]:
    """Whether the protagonist changes emotionally and how complex it gets."""
    arc = data.get("emotional_arc", {})
    arc_type = str(arc.get("arc_type", "")).upper()
    opening_valence = str(arc.get("opening", {}).get("valence", "")).upper()
    closing_valence = str(arc.get("closing", {}).get("valence", "")).upper()
    has_both_valences = opening_valence != "" and closing_valence != ""
    authenticity = str(data.get("authenticity", "")).upper()
    return {
        "emotion_arc_shift": 1 if arc_type == "SHIFT" else 0,
        "emotion_valence_shift": 1 if has_both_valences and opening_valence != closing_valence else 0,
        "emotion_complex_moments": len(data.get("complex_emotions", [])),
        "emotion_forced": 1 if authenticity == "FORCED" else 0,
    }


def _dialogue_metrics(data: dict) -> dict[str, float | int | None]:
    """Shares of subtext, exposition and filler lines."""
    lines = data.get("dialogue_analysis", [])
    counts = _count_labels(lines, "classification")
    total = len(lines)
    subtext_and_conflict = counts.get("SUBTEXT", 0) + counts.get("CONFLICT", 0)
    return {
        "dialogue_lines": total,
        "dialogue_subtext_density": _safe_rate(subtext_and_conflict, total),
        "dialogue_exposition_rate": _safe_rate(counts.get("EXPOSITION", 0), total),
        "dialogue_filler_rate": _safe_rate(counts.get("FILLER", 0), total),
    }


def _narrative_metrics(data: dict) -> dict[str, float | int | None]:
    """Share of story beats that change the story state."""
    beats = data.get("beats", [])
    counts = _count_labels(beats, "classification")
    total = len(beats)
    return {
        "narrative_beats": total,
        "narrative_effective_rate": _safe_rate(counts.get("DRIVER", 0), total),
        "narrative_redundant_rate": _safe_rate(counts.get("REDUNDANT", 0), total),
    }


def _consistency_metrics(data: dict) -> dict[str, float | int | None]:
    """Counts of the problems found inside the play, by type and severity."""
    issues = data.get("issues", [])
    type_counts = _count_labels(issues, "type")
    severity_counts = _count_labels(issues, "severity")
    repeated = type_counts.get("REPEATED_REVEAL", 0) + type_counts.get("REPEATED_TEXT", 0)
    return {
        "consistency_issues": len(issues),
        "consistency_major": severity_counts.get("MAJOR", 0),
        "consistency_contradictions": type_counts.get("CONTRADICTION", 0) + type_counts.get("KNOWLEDGE_ERROR", 0),
        "consistency_repeats": repeated,
        "consistency_staging_errors": type_counts.get("STAGING_ERROR", 0),
        "consistency_context_violations": type_counts.get("CONTEXT_VIOLATION", 0),
    }
