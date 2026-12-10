import json

import openpyxl

from play_eval.cli import main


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
    assert len(list((run_dir / "judge_prompts").iterdir())) == 6


def test_main_without_runs_returns_error_code(tmp_path):
    exit_code = main(["prompts", str(tmp_path)])

    assert exit_code == 1
