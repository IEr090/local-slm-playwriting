import logging
from pathlib import Path

from openpyxl import Workbook
from openpyxl.worksheet.worksheet import Worksheet

from anton.experiments.metrics import (
    RunResult,
    any_near_context_limit,
    largest_prompt_per_act,
    max_prompt_tokens,
    stage_totals,
    total_generated_tokens,
    total_prompt_tokens,
)


logger = logging.getLogger(__name__)

SUMMARY_SHEET = "Summary"
DEFAULT_TEMPERATURE = "default"
# Excel allows sheet names of at most 31 characters; "Run 001" is far below.
RUN_SHEET_PREFIX = "Run "
SECONDS_DIGITS = 2
SPEED_DIGITS = 1

# The columns of the Summary sheet; the journal repeats them after its own columns.
SUMMARY_COLUMNS = [
    "run id", "prompt", "repeat", "model", "num_ctx", "temperature", "status", "failed stage", "error",
    "total time s", "prompt tokens", "generated tokens", "max prompt tokens", "near context limit",
    "characters", "acts", "scenes", "places", "words", "model calls", "run folder",
]
STAGE_COLUMNS = ["stage", "calls", "time s", "prompt tokens", "generated tokens"]
CALL_COLUMNS = [
    "index", "stage", "act", "scene", "total s", "load s", "prompt eval s", "generation s",
    "prompt tokens", "generated tokens", "prompt tokens/s", "generated tokens/s", "near context limit",
]
ACT_COLUMNS = ["act", "scenes", "words", "largest prompt tokens"]
SPEECH_COLUMNS = ["character", "speeches"]


def summary_row(result: RunResult) -> dict[str, object]:
    """Return the values of the Summary columns for one run."""
    settings = result.settings
    structure = result.structure
    failed_stage = result.failed_stage.value if result.failed_stage is not None else ""
    return {
        "run id": settings.run_id,
        "prompt": settings.prompt,
        "repeat": settings.repeat,
        "model": settings.model,
        "num_ctx": settings.num_ctx,
        "temperature": temperature_label(settings.temperature),
        "status": result.status.value,
        "failed stage": failed_stage,
        "error": result.error,
        "total time s": round(result.total_seconds, SECONDS_DIGITS),
        "prompt tokens": total_prompt_tokens(result.calls),
        "generated tokens": total_generated_tokens(result.calls),
        "max prompt tokens": max_prompt_tokens(result.calls),
        "near context limit": any_near_context_limit(result.calls),
        "characters": structure.characters,
        "acts": structure.acts,
        "scenes": structure.scenes,
        "places": structure.places,
        "words": structure.words,
        "model calls": len(result.calls),
        "run folder": str(result.run_dir),
    }


def temperature_label(temperature: float | None) -> float | str:
    """Return the temperature, or "default" when the model's own temperature was used."""
    if temperature is None:
        return DEFAULT_TEMPERATURE
    return temperature


def write_results(path: Path, results: list[RunResult]) -> None:
    """Write the Summary sheet and one sheet per run, replacing the file without ever leaving a broken one."""
    logger.debug("Writing results path=%s run_count=%s", path, len(results))
    workbook = Workbook()
    summary_sheet = workbook.active
    summary_sheet.title = SUMMARY_SHEET
    summary_sheet.append(SUMMARY_COLUMNS)
    for result in results:
        row = summary_row(result)
        values = []
        for column in SUMMARY_COLUMNS:
            values.append(row[column])
        summary_sheet.append(values)

    for result in results:
        run_sheet = workbook.create_sheet(run_sheet_name(result.settings.run_id))
        _write_run_sheet(run_sheet, result)

    save_workbook(workbook, path)
    logger.info("Saved results path=%s run_count=%s", path, len(results))


def run_sheet_name(run_id: str) -> str:
    """Return the sheet name of a run, e.g. "Run 001" for "run_001"."""
    return RUN_SHEET_PREFIX + run_id.split("_")[-1]


def save_workbook(workbook: Workbook, path: Path) -> None:
    """Save into a temporary file first, so a crash or Ctrl+C never leaves a broken workbook."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    workbook.save(temporary)
    temporary.replace(path)


def _write_run_sheet(sheet: Worksheet, result: RunResult) -> None:
    """Write the environment, the stages, every call and the structure of one run under each other."""
    next_row = _write_environment(sheet, result)
    next_row = _write_table(sheet, next_row, "Stages", STAGE_COLUMNS, _stage_rows(result))
    next_row = _write_table(sheet, next_row, "Model calls", CALL_COLUMNS, _call_rows(result))
    next_row = _write_table(sheet, next_row, "Acts", ACT_COLUMNS, _act_rows(result))
    _write_table(sheet, next_row, "Speeches per character", SPEECH_COLUMNS, _speech_rows(result))


def _write_environment(sheet: Worksheet, result: RunResult) -> int:
    """Write the environment and the outcome of the run as name and value pairs; return the next free row."""
    environment = result.environment
    pairs = [
        ("started at", environment.started_at),
        ("run id", result.settings.run_id),
        ("prompt", environment.prompt),
        ("repeat", environment.repeat),
        ("status", result.status.value),
        ("failed stage", result.failed_stage.value if result.failed_stage is not None else ""),
        ("error", result.error),
        ("total time s", round(result.total_seconds, SECONDS_DIGITS)),
        ("chip", environment.chip),
        ("ram gb", environment.ram_gb),
        ("os", environment.os),
        ("ollama version", environment.ollama_version),
        ("model", environment.model),
        ("parameter size", environment.parameter_size),
        ("quantization level", environment.quantization_level),
        ("digest", environment.digest),
        ("num_ctx", environment.num_ctx),
        ("temperature", temperature_label(environment.temperature)),
        ("thinking", environment.thinking),
        ("kv cache type", environment.kv_cache_type),
        ("git commit", environment.git_commit),
        ("git dirty", environment.git_dirty),
        ("characters", result.structure.characters),
        ("history entries", result.structure.history_entries),
        ("run folder", str(result.run_dir)),
    ]
    rows = []
    for name, value in pairs:
        rows.append([name, value])
    return _write_table(sheet, 1, "Environment", ["name", "value"], rows)


def _write_table(sheet: Worksheet, start_row: int, title: str, header: list[str], rows: list[list[object]]) -> int:
    """Write a titled table from the given row; return the first row after it and one empty row."""
    sheet.cell(row=start_row, column=1, value=title)
    _write_values(sheet, start_row + 1, header)
    row_number = start_row + 2
    for values in rows:
        _write_values(sheet, row_number, values)
        row_number += 1
    return row_number + 1


def _write_values(sheet: Worksheet, row_number: int, values: list[object]) -> None:
    """Write the values into one row, starting at the first column."""
    for column_number, value in enumerate(values, start=1):
        sheet.cell(row=row_number, column=column_number, value=value)


def _stage_rows(result: RunResult) -> list[list[object]]:
    """Return a row for every stage that called the model."""
    rows = []
    for totals in stage_totals(result.calls):
        rows.append([
            totals.stage.value,
            totals.calls,
            round(totals.seconds, SECONDS_DIGITS),
            totals.prompt_tokens,
            totals.generated_tokens,
        ])
    return rows


def _call_rows(result: RunResult) -> list[list[object]]:
    """Return a row for every model call of the run."""
    rows = []
    for call in result.calls:
        rows.append([
            call.index,
            call.stage.value,
            call.act_number,
            call.scene_number,
            round(call.total_seconds, SECONDS_DIGITS),
            round(call.load_seconds, SECONDS_DIGITS),
            round(call.prompt_eval_seconds, SECONDS_DIGITS),
            round(call.eval_seconds, SECONDS_DIGITS),
            call.prompt_tokens,
            call.generated_tokens,
            round(call.prompt_tokens_per_second, SPEED_DIGITS),
            round(call.generated_tokens_per_second, SPEED_DIGITS),
            call.near_context_limit,
        ])
    return rows


def _act_rows(result: RunResult) -> list[list[object]]:
    """Return a row for every act: its scenes, its words and its largest prompt."""
    structure = result.structure
    largest_prompts = largest_prompt_per_act(result.calls)
    rows = []
    for act_number, scene_count in structure.scenes_per_act.items():
        rows.append([
            act_number,
            scene_count,
            structure.words_per_act.get(act_number, 0),
            largest_prompts.get(act_number, 0),
        ])
    return rows


def _speech_rows(result: RunResult) -> list[list[object]]:
    """Return a row for every speaker with the number of speeches, the most talkative first."""
    speeches = result.structure.speeches_per_character
    speakers = sorted(speeches, key=lambda speaker: speeches[speaker], reverse=True)
    rows = []
    for speaker in speakers:
        rows.append([speaker, speeches[speaker]])
    return rows
