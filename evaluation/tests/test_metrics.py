from play_eval.criterion import Criterion
from play_eval.metrics import compute_metrics


def test_compute_metrics_character_counts_ooc_share():
    data = {
        "dialogue_analysis": [
            {"classification": "IN_CHARACTER"},
            {"classification": "OOC"},
            {"classification": "NEUTRAL"},
            {"classification": "OOC"},
        ]
    }

    metrics = compute_metrics(Criterion.CHARACTER, data)

    assert metrics["character_lines"] == 4
    assert metrics["character_ooc_lines"] == 2
    assert metrics["character_ooc_rate"] == 0.5


def test_compute_metrics_logic_ignores_irrelevant_facts():
    data = {
        "facts": [
            {"status": "VIOLATED"},
            {"status": "MAINTAINED"},
            {"status": "MAINTAINED"},
            {"status": "IRRELEVANT"},
        ]
    }

    metrics = compute_metrics(Criterion.LOGIC, data)

    assert metrics["logic_facts"] == 4
    assert metrics["logic_violated"] == 1
    assert metrics["logic_break_rate"] == 0.3333


def test_compute_metrics_logic_without_checked_facts_returns_none_rate():
    metrics = compute_metrics(Criterion.LOGIC, {"facts": [{"status": "IRRELEVANT"}]})

    assert metrics["logic_break_rate"] is None


def test_compute_metrics_conflict_dropped_gets_negative_score():
    data = {"conflict_handling": {"classification": "DROPPED"}}

    metrics = compute_metrics(Criterion.CONFLICT, data)

    assert metrics["conflict_score"] == -5
    assert metrics["conflict_dropped"] == 1


def test_compute_metrics_emotion_detects_valence_shift():
    data = {
        "emotional_arc": {
            "arc_type": "SHIFT",
            "opening": {"valence": "NEGATIVE"},
            "closing": {"valence": "POSITIVE"},
        },
        "complex_emotions": [{"moment_id": 1}],
        "authenticity": "FORCED",
    }

    metrics = compute_metrics(Criterion.EMOTION, data)

    assert metrics["emotion_arc_shift"] == 1
    assert metrics["emotion_valence_shift"] == 1
    assert metrics["emotion_complex_moments"] == 1
    assert metrics["emotion_forced"] == 1


def test_compute_metrics_dialogue_counts_subtext_density():
    data = {
        "dialogue_analysis": [
            {"classification": "SUBTEXT"},
            {"classification": "CONFLICT"},
            {"classification": "EXPOSITION"},
            {"classification": "FILLER"},
        ]
    }

    metrics = compute_metrics(Criterion.DIALOGUE, data)

    assert metrics["dialogue_subtext_density"] == 0.5
    assert metrics["dialogue_exposition_rate"] == 0.25
    assert metrics["dialogue_filler_rate"] == 0.25


def test_compute_metrics_narrative_counts_driver_share():
    data = {
        "beats": [
            {"classification": "DRIVER"},
            {"classification": "STATIC"},
            {"classification": "REDUNDANT"},
            {"classification": "REDUNDANT"},
        ]
    }

    metrics = compute_metrics(Criterion.NARRATIVE, data)

    assert metrics["narrative_beats"] == 4
    assert metrics["narrative_effective_rate"] == 0.25
    assert metrics["narrative_redundant_rate"] == 0.5


def test_compute_metrics_consistency_groups_issue_types():
    data = {
        "issues": [
            {"type": "CONTRADICTION", "severity": "MAJOR"},
            {"type": "KNOWLEDGE_ERROR", "severity": "MINOR"},
            {"type": "REPEATED_REVEAL", "severity": "MAJOR"},
            {"type": "REPEATED_TEXT", "severity": "MINOR"},
            {"type": "STAGING_ERROR", "severity": "MINOR"},
        ]
    }

    metrics = compute_metrics(Criterion.CONSISTENCY, data)

    assert metrics["consistency_issues"] == 5
    assert metrics["consistency_major"] == 2
    assert metrics["consistency_contradictions"] == 2
    assert metrics["consistency_repeats"] == 2
    assert metrics["consistency_staging_errors"] == 1
