import json

import openpyxl
import pytest

from play_eval.run_loader import find_run_dirs, load_play_run


def write_run(experiment_dir, run_name):
    run_dir = experiment_dir / run_name
    run_dir.mkdir(parents=True)
    (run_dir / "play.txt").write_text("АННА: Привет.", encoding="utf-8")
    (run_dir / "cast.json").write_text(json.dumps({"characters": []}), encoding="utf-8")
    return run_dir


def write_results(experiment_dir, run_name, model, prompt):
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Summary"
    sheet.append(["run id", "prompt", "model"])
    sheet.append([run_name, prompt, model])
    workbook.save(experiment_dir / "results.xlsx")


def test_load_play_run_reads_files_and_summary(tmp_path):
    experiment_dir = tmp_path / "2026-12-08_20-01-11"
    run_dir = write_run(experiment_dir, "run_003")
    write_results(experiment_dir, "run_003", "qwen3:14b", "A doctor waits.")

    play_run = load_play_run(run_dir)

    assert play_run.play_text == "АННА: Привет."
    assert play_run.model_name == "qwen3:14b"
    assert play_run.user_prompt == "A doctor waits."
    assert play_run.script_id() == "2026-12-08_20-01-11/run_003"


def test_load_play_run_without_results_file_uses_empty_prompt(tmp_path):
    run_dir = write_run(tmp_path / "exp", "run_001")

    play_run = load_play_run(run_dir)

    assert play_run.user_prompt == ""
    assert play_run.model_name == ""


def test_load_play_run_missing_play_raises_file_not_found(tmp_path):
    run_dir = tmp_path / "exp" / "run_001"
    run_dir.mkdir(parents=True)

    with pytest.raises(FileNotFoundError):
        load_play_run(run_dir)


def test_find_run_dirs_expands_experiment_folder(tmp_path):
    experiment_dir = tmp_path / "exp"
    write_run(experiment_dir, "run_001")
    write_run(experiment_dir, "run_002")

    run_dirs = find_run_dirs([experiment_dir])

    assert [path.name for path in run_dirs] == ["run_001", "run_002"]
