"""Sends the judge prompts of one run and stores the answers."""

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from play_eval.answer_parser import parse_judge_answer
from play_eval.criterion import Criterion
from play_eval.judge_client import JudgeClient
from play_eval.play_run import PlayRun
from play_eval.prompt_builder import PromptBuilder

logger = logging.getLogger(__name__)

RAW_ANSWER_SUFFIX = ".raw.txt"
REPAIR_INSTRUCTION = (
    "\n\nYour previous answer could not be used: {error}.\n"
    "Answer again with one valid JSON object only, without any other text."
)


@dataclass
class JudgeRunResult:
    """What happened to each criterion of one run."""

    saved: list[Criterion] = field(default_factory=list)
    skipped: list[Criterion] = field(default_factory=list)
    failed: list[Criterion] = field(default_factory=list)


class JudgeRunner:
    """Asks the judge about the selected criteria and writes judge/<criterion>.json."""

    def __init__(
        self,
        judge_client: JudgeClient,
        prompt_builder: PromptBuilder,
        answer_folder_name: str,
        explain: bool = False,
        criteria: list[Criterion] | None = None,
    ):
        self.judge_client = judge_client
        self.prompt_builder = prompt_builder
        self.answer_folder_name = answer_folder_name
        self.explain = explain
        self.criteria = criteria if criteria is not None else list(Criterion)

    def judge_run(self, play_run: PlayRun, overwrite: bool = False) -> JudgeRunResult:
        """Run all criteria for one play.

        Existing answers are kept unless overwrite is true, so a repeated
        call does not pay for the same judgment twice.

        Args:
            play_run: The run to judge.
            overwrite: Ask the judge again even if an answer file exists.

        Returns:
            Which criteria were saved, skipped or failed.
        """
        logger.debug("Judging run script_id=%s", play_run.script_id())
        answer_dir = play_run.run_dir / self.answer_folder_name
        answer_dir.mkdir(exist_ok=True)

        result = JudgeRunResult()
        for criterion in self.criteria:
            answer_path = answer_dir / criterion.answer_file_name()
            if answer_path.exists() and not overwrite:
                result.skipped.append(criterion)
                continue

            is_saved = self._judge_criterion(criterion, play_run, answer_path)
            if is_saved:
                result.saved.append(criterion)
            else:
                result.failed.append(criterion)

        logger.info(
            "Judged run script_id=%s saved=%s skipped=%s failed=%s",
            play_run.script_id(),
            len(result.saved),
            len(result.skipped),
            len(result.failed),
        )
        return result

    def _judge_criterion(self, criterion: Criterion, play_run: PlayRun, answer_path: Path) -> bool:
        """Ask once, repair once, then save the answer. Return True if saved."""
        prompt = self.prompt_builder.build(criterion, play_run, self.explain)
        answer_text = self.judge_client.complete(criterion, prompt)

        try:
            data = parse_judge_answer(criterion, answer_text)
        except ValueError as first_error:
            logger.warning("Bad judge answer, asking again criterion=%s error=%s", criterion.value, first_error)
            repair_prompt = prompt + REPAIR_INSTRUCTION.format(error=first_error)
            answer_text = self.judge_client.complete(criterion, repair_prompt)
            try:
                data = parse_judge_answer(criterion, answer_text)
            except ValueError as second_error:
                logger.warning("Judge answer rejected criterion=%s error=%s", criterion.value, second_error)
                raw_path = answer_path.with_name(answer_path.name + RAW_ANSWER_SUFFIX)
                raw_path.write_text(answer_text, encoding="utf-8")
                return False

        answer_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
