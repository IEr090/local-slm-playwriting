import json
from pathlib import Path

from play_eval.consistency import (
    build_consistency_prompt,
    judge_and_save,
    judge_consistency,
    number_play_lines,
    summarize_issues,
)
from play_eval.play_run import PlayRun

PLAY_TEXT = "ЛИАМ: Я сын смотрителя.\n\nТОМАС: Мы были братьями, Лиам."


def build_play_run() -> PlayRun:
    return PlayRun(
        run_dir=Path("output/exp/run_001"),
        experiment_name="exp",
        run_name="run_001",
        model_name="qwen3:14b",
        user_prompt="A lighthouse keeper's children return.",
        play_text=PLAY_TEXT,
        cast={"characters": [{"name": "Лиам", "surname": "Хилл", "personality": "Closed"}]},
    )


class SequenceClient:
    """Fake judge that returns the given answers one after another."""

    def __init__(self, answers: list[str]):
        self.answers = answers
        self.call_count = 0

    def complete(self, prompt: str) -> str:
        answer = self.answers[self.call_count]
        self.call_count += 1
        return answer


def test_number_play_lines_prefixes_non_empty_lines_with_their_index():
    assert number_play_lines("A: one\n\nB: two") == "L1| A: one\n\nL3| B: two"


def test_build_consistency_prompt_fills_all_placeholders():
    prompt = build_consistency_prompt(build_play_run())

    assert "L1| ЛИАМ: Я сын смотрителя." in prompt
    assert "L3| ТОМАС:" in prompt
    assert "lighthouse keeper" in prompt
    assert "Лиам Хилл" in prompt
    for placeholder in ("{CONTEXT}", "{CONTINUATION}", "{MODEL}", "{SCRIPT_ID}"):
        assert placeholder not in prompt


def test_judge_consistency_asks_again_once_on_invalid_answer():
    client = SequenceClient(["no json", json.dumps({"issues": []})])

    data = judge_consistency(client, build_play_run())

    assert data == {"issues": []}
    assert client.call_count == 2


def test_judge_and_save_reuses_saved_answer_without_asking(tmp_path):
    answer_path = tmp_path / "answer.json"
    answer_path.write_text(json.dumps({"issues": [{"type": "CONTRADICTION"}]}), encoding="utf-8")
    client = SequenceClient([])

    data = judge_and_save(client, build_play_run(), answer_path, overwrite=False)

    assert len(data["issues"]) == 1
    assert client.call_count == 0


def test_summarize_issues_counts_types_and_checks_quotes():
    data = {
        "issues": [
            {
                "type": "CONTRADICTION",
                "severity": "MAJOR",
                "evidence": [
                    {"line": 1, "quote": "Я сын смотрителя"},
                    {"line": 3, "quote": "Мы были братьями"},
                ],
            },
            {"type": "REPEATED_TEXT", "severity": "MINOR", "evidence": [{"line": 1, "quote": "Этого нет в тексте"}]},
        ]
    }

    metrics = summarize_issues(data, build_play_run())

    assert metrics["consistency_issues"] == 2
    assert metrics["consistency_major"] == 1
    assert metrics["consistency_contradictions"] == 1
    assert metrics["consistency_repeats"] == 1
    assert metrics["consistency_evidence_quotes"] == 3
    assert metrics["consistency_quotes_anywhere_rate"] == round(2 / 3, 4)
