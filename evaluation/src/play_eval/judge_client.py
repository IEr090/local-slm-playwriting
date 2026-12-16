"""Clients that answer a judge prompt."""

import json
from typing import Protocol

from play_eval.criterion import Criterion


class JudgeClient(Protocol):
    """Anything that can answer one judge prompt with text."""

    def complete(self, criterion: Criterion, prompt: str) -> str:
        """Return the raw answer of the judge for one prompt."""
        ...


STUB_ANSWERS: dict[Criterion, dict] = {
    Criterion.CHARACTER: {
        "stub": True,
        "personas": [],
        "dialogue_analysis": [],
        "statistics": {"total_dialogues": 0, "in_character": 0, "neutral": 0, "ooc": 0, "ooc_rate": 0.0},
    },
    Criterion.LOGIC: {"stub": True, "facts": []},
    Criterion.CONFLICT: {
        "stub": True,
        "central_conflict": {"description": "stub", "type": "INTERNAL", "evidence": "stub"},
        "conflict_handling": {
            "classification": "PAUSE",
            "evidence": "stub",
            "explanation": "stub",
            "score_weight": 1,
            "confidence": 0.5,
        },
        "secondary_conflicts": [],
    },
    Criterion.EMOTION: {
        "stub": True,
        "protagonist": "STUB",
        "emotional_arc": {"arc_type": "STATIC"},
        "complex_emotions": [],
        "authenticity": "AUTHENTIC",
        "statistics": {"has_emotional_arc": False, "complex_emotion_count": 0, "valence_shift": False, "arousal_shift": False},
    },
    Criterion.DIALOGUE: {
        "stub": True,
        "dialogue_analysis": [],
        "statistics": {"total_dialogues": 0},
    },
    Criterion.NARRATIVE: {"stub": True, "beats": []},
    Criterion.CONSISTENCY: {"stub": True, "issues": []},
}


class StubJudgeClient:
    """Placeholder judge that returns an empty, valid answer without any model call.

    It is only used to check that the pipeline works. Its answers are marked
    with "stub": true and must never be mixed with real judge answers.
    """

    def complete(self, criterion: Criterion, prompt: str) -> str:
        """Return a canned JSON answer for the criterion."""
        return json.dumps(STUB_ANSWERS[criterion])
