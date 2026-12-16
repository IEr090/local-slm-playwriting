"""Fills the DramaBench templates with the data of one run."""

import logging
from pathlib import Path

from play_eval.criterion import Criterion
from play_eval.play_run import PlayRun

logger = logging.getLogger(__name__)

NUMBERED_CRITERIA = (Criterion.CONSISTENCY,)
DEFAULT_PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"

EXPLAIN_INSTRUCTION = """

## Additional requirement: explain your judgment

Keep the JSON format described above and add these fields:

- In every item of every list in your answer (each dialogue line, fact, beat or
  moment) add a field "reason": one short sentence that says why you chose this
  label. Quote the key words from the text.
- At the top level add a field "overall_reasoning": a short paragraph (5-10
  sentences) that says what you checked, which parts of the text you compared,
  what you decided not to count and why, and whether you also looked for
  contradictions inside the play itself and not only against the context.
- At the top level add a field "possible_problems_missed": a list of up to 5
  short statements about problems in the play that this task did not ask you to
  label but that you noticed, for example repeated scenes or contradictions.

Answer with one valid JSON object only.
"""

CHARACTER_FIELDS = (
    "name",
    "surname",
    "age",
    "gender",
    "occupation_social_role",
    "personality",
    "biography",
    "dramatic_role",
    "goal",
    "motivation",
    "fear_weakness",
    "internal_conflict",
)


class PromptBuilder:
    """Builds the judge prompt of one criterion for one run."""

    def __init__(self, prompts_dir: Path = DEFAULT_PROMPTS_DIR):
        self.prompts_dir = prompts_dir

    def build(self, criterion: Criterion, play_run: PlayRun, explain: bool = False) -> str:
        """Fill the template of the criterion with the run data.

        The templates contain JSON braces, so the placeholders are replaced
        with plain string replacement instead of str.format.

        Args:
            criterion: The dimension to judge.
            play_run: The run to judge.
            explain: Ask the judge to give a reason for every label and an
                overall explanation. This changes the prompt, so answers with
                and without explanations are different experiments.

        Returns:
            The full prompt text.

        Raises:
            FileNotFoundError: If the template file does not exist.
        """
        template_path = self.prompts_dir / criterion.template_file_name()
        if not template_path.is_file():
            raise FileNotFoundError(f"Missing prompt template {template_path}")

        prompt = template_path.read_text(encoding="utf-8")
        prompt = prompt.replace("{CONTEXT}", build_context_text(play_run))
        prompt = prompt.replace("{CONTINUATION}", _build_play_text(criterion, play_run))
        prompt = prompt.replace("{MODEL}", play_run.model_name or "unknown")
        prompt = prompt.replace("{SCRIPT_ID}", play_run.script_id())
        if explain:
            prompt = prompt + EXPLAIN_INSTRUCTION
        logger.debug("Built prompt criterion=%s explain=%s length=%s", criterion.value, explain, len(prompt))
        return prompt


def _build_play_text(criterion: Criterion, play_run: PlayRun) -> str:
    """Return the play text, with line numbers for criteria that quote lines."""
    if criterion not in NUMBERED_CRITERIA:
        return play_run.play_text
    return number_play_lines(play_run.play_text)


def number_play_lines(play_text: str) -> str:
    """Prefix every non-empty line with L<n>| where n is its 1-based line index.

    The index is the position in play.txt, so the numbers in the judge answer
    can be checked against the file.
    """
    numbered_lines: list[str] = []
    for line_index, line in enumerate(play_text.splitlines(), start=1):
        if line.strip() == "":
            numbered_lines.append(line)
        else:
            numbered_lines.append(f"L{line_index}| {line}")
    return "\n".join(numbered_lines)


def build_context_text(play_run: PlayRun) -> str:
    """Describe what was known before the play was written.

    The context is the original request of the user plus short cards of the
    planned characters. The judge uses it as the ground truth for facts and
    for character voices.

    Args:
        play_run: The run to describe.

    Returns:
        Plain text for the {CONTEXT} placeholder.
    """
    lines: list[str] = []
    lines.append("ORIGINAL REQUEST OF THE USER:")
    lines.append(play_run.user_prompt or "(not available)")
    lines.append("")
    lines.append("PLANNED CHARACTERS:")

    for character in play_run.cast.get("characters", []):
        lines.extend(_describe_character(character))

    return "\n".join(lines)


def _describe_character(character: dict) -> list[str]:
    """Return the text lines that describe one character card."""
    lines: list[str] = []
    full_name = f"{character.get('name', '')} {character.get('surname', '')}".strip()
    lines.append(f"- {full_name}")

    for field_name in CHARACTER_FIELDS:
        if field_name in ("name", "surname"):
            continue
        value = character.get(field_name)
        if value:
            lines.append(f"  {field_name}: {value}")

    for relationship in character.get("relationships", []):
        description = relationship.get("description")
        if description:
            lines.append(f"  relationship: {description}")

    return lines
