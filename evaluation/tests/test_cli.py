import json

import openpyxl

from play_eval.cli import _build_openai_answer_folder, main


def write_run(tmp_path):
    run_dir = tmp_path / "exp" / "run_001"
    run_dir.mkdir(parents=True)
    (run_dir / "play.txt").write_text("АННА: Привет, Платон, как твои дела?", encoding="utf-8")
    (run_dir / "cast.json").write_text(json.dumps({"characters": []}), encoding="utf-8")
    return run_dir


def test_main_judge_with_stub_then_score_writes_report(tmp_path):
    run_dir = write_run(tmp_path)
    report_path = tmp_path / "report.xlsx"

    judge_code = main(["judge", str(run_dir), "--client", "stub"])
    score_code = main(["score", str(run_dir), "--judge-folder", "judge_stub", "--output", str(report_path)])

    assert judge_code == 0
    assert score_code == 0
    sheet = openpyxl.load_workbook(report_path).active
    header = [cell.value for cell in sheet[1]]
    assert "rule_speeches" in header
    assert "conflict_score" in header


def test_main_prompts_writes_six_prompt_files(tmp_path):
    run_dir = write_run(tmp_path)

    exit_code = main(["prompts", str(run_dir)])

    assert exit_code == 0
    assert len(list((run_dir / "judge_prompts").iterdir())) == 7


def test_main_without_runs_returns_error_code(tmp_path):
    exit_code = main(["prompts", str(tmp_path)])

    assert exit_code == 1


def test_main_judge_openai_without_key_returns_error_code(tmp_path, monkeypatch):
    run_dir = write_run(tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    exit_code = main(["judge", str(run_dir), "--client", "openai"])

    assert exit_code == 1
    assert not (run_dir / "judge_gpt-6-luna").exists()


def test_build_openai_answer_folder_default_effort_uses_short_name():
    folder_name = _build_openai_answer_folder("gpt-6-luna", "low")

    assert folder_name == "judge_gpt-6-luna"


def test_build_openai_answer_folder_other_effort_adds_effort_to_name():
    folder_name = _build_openai_answer_folder("gpt-6-luna", "high")

    assert folder_name == "judge_gpt-6-luna_high"


def test_build_openai_answer_folder_explain_adds_explain_to_name():
    folder_name = _build_openai_answer_folder("gpt-6-luna", "high", True)

    assert folder_name == "judge_gpt-6-luna_high_explain"


def test_build_openai_answer_folder_tag_is_added_last():
    folder_name = _build_openai_answer_folder("gpt-6-luna", "high", False, "r2")

    assert folder_name == "judge_gpt-6-luna_high_r2"
