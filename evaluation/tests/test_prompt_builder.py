from pathlib import Path

from play_eval.criterion import Criterion
from play_eval.play_run import PlayRun
from play_eval.prompt_builder import PromptBuilder, build_context_text


def build_play_run() -> PlayRun:
    return PlayRun(
        run_dir=Path("output/exp/run_001"),
        experiment_name="exp",
        run_name="run_001",
        model_name="qwen3:14b",
        user_prompt="A doctor waits for a letter.",
        play_text="ПЛАТОН: Я жду.",
        cast={
            "characters": [
                {
                    "name": "Платон",
                    "surname": "Ильин",
                    "personality": "Closed",
                    "relationships": [{"description": "Brother of Anna"}],
                }
            ]
        },
    )


def test_build_context_text_contains_prompt_and_character_card():
    context_text = build_context_text(build_play_run())

    assert "A doctor waits for a letter." in context_text
    assert "- Платон Ильин" in context_text
    assert "personality: Closed" in context_text
    assert "relationship: Brother of Anna" in context_text


def test_build_fills_all_placeholders(tmp_path):
    template = 'Context: {CONTEXT}\nPlay: {CONTINUATION}\nModel: {MODEL}\nId: {SCRIPT_ID}\n{"json": 1}'
    (tmp_path / Criterion.LOGIC.template_file_name()).write_text(template, encoding="utf-8")
    prompt_builder = PromptBuilder(tmp_path)

    prompt = prompt_builder.build(Criterion.LOGIC, build_play_run())

    assert "ПЛАТОН: Я жду." in prompt
    assert "Model: qwen3:14b" in prompt
    assert "Id: exp/run_001" in prompt
    assert '{"json": 1}' in prompt
    assert "{CONTEXT}" not in prompt


def test_build_real_templates_leave_no_placeholders():
    prompt_builder = PromptBuilder()

    for criterion in Criterion:
        prompt = prompt_builder.build(criterion, build_play_run())

        assert "{CONTINUATION}" not in prompt
        assert "{CONTEXT}" not in prompt
        assert "{MODEL}" not in prompt
        assert "{SCRIPT_ID}" not in prompt
