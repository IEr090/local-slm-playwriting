import json
from pathlib import Path

from play_eval.criterion import Criterion
from play_eval.judge_client import StubJudgeClient
from play_eval.judge_runner import JudgeRunner
from play_eval.play_run import PlayRun
from play_eval.prompt_builder import PromptBuilder


class BrokenJudgeClient:
    """Fake judge that never returns valid JSON."""

    def __init__(self):
        self.call_count = 0

    def complete(self, criterion: Criterion, prompt: str) -> str:
        self.call_count += 1
        return "no json here"


def build_play_run(run_dir: Path) -> PlayRun:
    return PlayRun(
        run_dir=run_dir,
        experiment_name="exp",
        run_name="run_001",
        model_name="m",
        user_prompt="prompt",
        play_text="АННА: Привет.",
        cast={"characters": []},
    )


def test_judge_run_stub_client_saves_seven_answers(tmp_path):
    runner = JudgeRunner(StubJudgeClient(), PromptBuilder(), "judge_stub")

    result = runner.judge_run(build_play_run(tmp_path))

    assert len(result.saved) == 7
    assert len(result.failed) == 0
    saved_files = sorted(path.name for path in (tmp_path / "judge_stub").iterdir())
    assert "logic_consistency.json" in saved_files
    data = json.loads((tmp_path / "judge_stub" / "logic_consistency.json").read_text(encoding="utf-8"))
    assert data["stub"] is True


def test_judge_run_existing_answers_are_skipped(tmp_path):
    runner = JudgeRunner(StubJudgeClient(), PromptBuilder(), "judge_stub")
    runner.judge_run(build_play_run(tmp_path))

    result = runner.judge_run(build_play_run(tmp_path))

    assert len(result.skipped) == 7
    assert len(result.saved) == 0


def test_judge_run_overwrite_asks_again(tmp_path):
    runner = JudgeRunner(StubJudgeClient(), PromptBuilder(), "judge_stub")
    runner.judge_run(build_play_run(tmp_path))

    result = runner.judge_run(build_play_run(tmp_path), overwrite=True)

    assert len(result.saved) == 7


def test_judge_run_invalid_answers_are_asked_twice_and_marked_failed(tmp_path):
    broken_client = BrokenJudgeClient()
    runner = JudgeRunner(broken_client, PromptBuilder(), "judge")

    result = runner.judge_run(build_play_run(tmp_path))

    assert len(result.failed) == 7
    assert broken_client.call_count == 14
    assert (tmp_path / "judge" / "logic_consistency.json.raw.txt").is_file()
    assert not (tmp_path / "judge" / "logic_consistency.json").exists()


def test_judge_run_only_selected_criteria_asks_only_those(tmp_path):
    runner = JudgeRunner(
        StubJudgeClient(), PromptBuilder(), "judge_stub", criteria=[Criterion.CONSISTENCY]
    )

    result = runner.judge_run(build_play_run(tmp_path))

    assert result.saved == [Criterion.CONSISTENCY]
    assert len(list((tmp_path / "judge_stub").iterdir())) == 1
