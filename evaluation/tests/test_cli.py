import json

import openpyxl

from play_eval.cli import main


def write_run(tmp_path):
    run_dir = tmp_path / "exp" / "run_001"
    run_dir.mkdir(parents=True)
    (run_dir / "play.txt").write_text("АННА: Привет, Платон, как твои дела?", encoding="utf-8")
    (run_dir / "cast.json").write_text(json.dumps({"characters": []}), encoding="utf-8")
    return run_dir


def test_main_check_with_stub_writes_report_and_saves_answer(tmp_path):
    run_dir = write_run(tmp_path)
    report_path = tmp_path / "report.xlsx"

    exit_code = main(["check", str(run_dir), "--client", "stub", "--output", str(report_path)])

    assert exit_code == 0
    assert (run_dir / "consistency_stub.json").is_file()
    sheet = openpyxl.load_workbook(report_path).active
    header = [cell.value for cell in sheet[1]]
    assert "rule_speeches" in header
    assert "consistency_issues" in header


def test_main_compare_with_stub_writes_all_ties(tmp_path):
    first_dir = write_run(tmp_path)
    second_dir = tmp_path / "exp" / "run_002"
    second_dir.mkdir()
    (second_dir / "play.txt").write_text("БОРИС: Здравствуйте.", encoding="utf-8")
    (second_dir / "cast.json").write_text(json.dumps({"characters": []}), encoding="utf-8")
    output_path = tmp_path / "pair.json"

    exit_code = main(["compare", str(first_dir), str(second_dir), "--output", str(output_path)])

    assert exit_code == 0
    result = json.loads(output_path.read_text(encoding="utf-8"))
    assert set(result["winners"].values()) == {"tie"}


def test_main_without_runs_returns_error_code(tmp_path):
    exit_code = main(["check", str(tmp_path)])

    assert exit_code == 1


def test_main_openai_without_key_returns_error_code(tmp_path, monkeypatch):
    run_dir = write_run(tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    exit_code = main(["check", str(run_dir), "--client", "openai"])

    assert exit_code == 1
