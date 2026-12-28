"""Clients that answer a judge prompt."""

import json
from typing import Protocol


class JudgeClient(Protocol):
    """Anything that can answer one judge prompt with text."""

    def complete(self, prompt: str) -> str:
        """Return the raw answer of the judge for one prompt."""
        ...


class StubJudgeClient:
    """Fake judge for dry runs and tests. It finds no problems and calls every pair a tie."""

    def complete(self, prompt: str) -> str:
        """Return a valid answer for the consistency prompt or the pairwise prompt."""
        if "=== PLAY A ===" in prompt:
            from play_eval.pairwise import PAIRWISE_CRITERIA

            return json.dumps({"results": {name: {"winner": "TIE", "reason": "stub"} for name in PAIRWISE_CRITERIA}})
        return json.dumps({"stub": True, "issues": []})
