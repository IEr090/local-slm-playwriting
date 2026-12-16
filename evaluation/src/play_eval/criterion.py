"""The six evaluation criteria and their file names."""

from enum import Enum


class Criterion(Enum):
    """One judged dimension of a play. The value is the template file stem."""

    CHARACTER = "character_consistency"
    LOGIC = "logic_consistency"
    CONFLICT = "conflict_handling"
    EMOTION = "emotional_depth"
    DIALOGUE = "dialogue_quality"
    NARRATIVE = "narrative_efficiency"
    CONSISTENCY = "internal_consistency"

    def template_file_name(self) -> str:
        """Return the file name of the prompt template of this criterion."""
        return f"{self.value}_prompt.txt"

    def answer_file_name(self) -> str:
        """Return the file name where the judge answer is stored."""
        return f"{self.value}.json"
