"""Reads a run folder of the main project into a PlayRun."""

import json
import logging
from pathlib import Path

import openpyxl

from play_eval.play_run import PlayRun

logger = logging.getLogger(__name__)

PLAY_FILE_NAME = "play.txt"
CAST_FILE_NAME = "cast.json"
RESULTS_FILE_NAME = "results.xlsx"
SUMMARY_SHEET_NAME = "Summary"
RUN_FOLDER_PREFIX = "run_"


def load_play_run(run_dir: Path) -> PlayRun:
    """Read play.txt, cast.json and the run summary of one run folder.

    Args:
        run_dir: Folder of one run, for example output/<experiment>/run_003.

    Returns:
        The loaded run.

    Raises:
        FileNotFoundError: If play.txt or cast.json is missing.
    """
    play_path = run_dir / PLAY_FILE_NAME
    cast_path = run_dir / CAST_FILE_NAME
    if not play_path.is_file():
        raise FileNotFoundError(f"Missing {PLAY_FILE_NAME} in {run_dir}")
    if not cast_path.is_file():
        raise FileNotFoundError(f"Missing {CAST_FILE_NAME} in {run_dir}")

    play_text = play_path.read_text(encoding="utf-8")
    cast = json.loads(cast_path.read_text(encoding="utf-8"))
    summary_row = _read_summary_row(run_dir)

    model_name = str(summary_row.get("model") or "")
    user_prompt = str(summary_row.get("prompt") or "")
    logger.debug("Loaded run run_dir=%s model=%s", run_dir, model_name)

    return PlayRun(
        run_dir=run_dir,
        experiment_name=run_dir.parent.name,
        run_name=run_dir.name,
        model_name=model_name,
        user_prompt=user_prompt,
        play_text=play_text,
        cast=cast,
    )


def find_run_dirs(paths: list[Path]) -> list[Path]:
    """Expand experiment folders into their run folders.

    A path that contains play.txt is a run folder and is kept as it is.
    Any other path is searched for run_* subfolders that contain play.txt.

    Args:
        paths: Run folders or experiment folders.

    Returns:
        Sorted list of run folders.
    """
    run_dirs: list[Path] = []

    for path in paths:
        if (path / PLAY_FILE_NAME).is_file():
            run_dirs.append(path)
            continue

        for child in sorted(path.glob(f"{RUN_FOLDER_PREFIX}*")):
            if (child / PLAY_FILE_NAME).is_file():
                run_dirs.append(child)

    return run_dirs


def _read_summary_row(run_dir: Path) -> dict:
    """Return the Summary row of this run from results.xlsx, or an empty dict."""
    results_path = run_dir.parent / RESULTS_FILE_NAME
    if not results_path.is_file():
        logger.warning("Missing results file path=%s", results_path)
        return {}

    workbook = openpyxl.load_workbook(results_path, read_only=True)
    if SUMMARY_SHEET_NAME not in workbook.sheetnames:
        logger.warning("Missing summary sheet path=%s", results_path)
        return {}

    rows = list(workbook[SUMMARY_SHEET_NAME].iter_rows(values_only=True))
    if len(rows) < 2:
        return {}

    column_names = [str(name) for name in rows[0]]
    for row in rows[1:]:
        row_values = dict(zip(column_names, row))
        if row_values.get("run id") == run_dir.name:
            return row_values

    logger.warning("Run not found in summary run=%s path=%s", run_dir.name, results_path)
    return {}
