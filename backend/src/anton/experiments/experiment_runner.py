import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Protocol

from anton.experiments.environment import EnvironmentSource, MachineInfo
from anton.experiments.journal import append_to_journal
from anton.experiments.metrics import (
    EnvironmentInfo,
    MetricsRecorder,
    PipelineStage,
    RunResult,
    RunSettings,
    RunStatus,
    StructureMetrics,
)
from anton.experiments.pipeline import CAST_FILE, STORY_FILE, PlayPipeline
from anton.experiments.prompt_table import PromptRow
from anton.experiments.result_workbook import write_results
from anton.experiments.structure_metrics import measure_structure
from anton.infrastructure.config import Settings
from anton.infrastructure.pdf import PdfRenderer
from anton.infrastructure.slm import CallRecorder, OllamaClient, SLMClient
from anton.infrastructure.storage import JsonCastRepository, JsonStoryRepository


logger = logging.getLogger(__name__)

EXPERIMENT_ID_FORMAT = "%Y-%m-%d_%H-%M-%S"
STARTED_AT_FORMAT = "%Y-%m-%d %H:%M:%S"
RESULTS_FILE = "results.xlsx"
JOURNAL_FILE = "journal.xlsx"
MAX_ERROR_LENGTH = 300
PROMPT_PREVIEW_LENGTH = 60


class ClientFactory(Protocol):
    """Define an interface that creates the model client of one run."""

    def create(self, settings: RunSettings, recorder: CallRecorder) -> SLMClient:
        """Return a new model client with the run's model settings that reports every call to the recorder."""
        ...


class OllamaClientFactory(ClientFactory):
    """Create an Ollama client for every run."""

    def __init__(self, thinking: bool) -> None:
        """Initialize the factory with the thinking setting of the application."""
        self.thinking = thinking

    def create(self, settings: RunSettings, recorder: CallRecorder) -> SLMClient:
        """Return an Ollama client with the run's model, context window and temperature."""
        return OllamaClient(
            model=settings.model,
            num_ctx=settings.num_ctx,
            thinking=self.thinking,
            temperature=settings.temperature,
            recorder=recorder,
        )


def plan_runs(rows: list[PromptRow], settings: Settings) -> list[RunSettings]:
    """Turn every row into as many runs as it repeats, filling empty cells with the defaults of the settings."""
    runs = []
    for row in rows:
        model = row.model if row.model is not None else settings.ollama_model
        num_ctx = row.num_ctx if row.num_ctx is not None else settings.ollama_num_ctx
        for repeat in range(1, row.repeats + 1):
            run_id = f"run_{len(runs) + 1:03d}"
            runs.append(RunSettings(
                run_id=run_id,
                prompt=row.prompt,
                repeat=repeat,
                model=model,
                num_ctx=num_ctx,
                temperature=row.temperature,
            ))
    return runs


def select_run(runs: list[RunSettings], run_id: str) -> list[RunSettings]:
    """Return only the planned run with the given id, keeping its id.

    Raises:
        ValueError: When no planned run has this id; the message lists the existing ids.
    """
    for settings in runs:
        if settings.run_id == run_id:
            return [settings]

    existing_ids = ", ".join(settings.run_id for settings in runs)
    logger.warning("Run id is not planned run_id=%s", run_id)
    raise ValueError(f"There is no run {run_id}. Existing runs: {existing_ids}.")


def limit_runs(runs: list[RunSettings], count: int) -> list[RunSettings]:
    """Return the first runs of the plan, at most the given count."""
    return runs[:count]


class ExperimentRunner:
    """Run every planned play one after another and save the results after each of them."""

    def __init__(
        self,
        client_factory: ClientFactory,
        environment_source: EnvironmentSource,
        pdf_renderer: PdfRenderer,
        thinking: bool,
    ) -> None:
        """Initialize the runner with what creates the clients, reads the environment and typesets the plays."""
        self.client_factory = client_factory
        self.environment_source = environment_source
        self.pdf_renderer = pdf_renderer
        self.thinking = thinking

    async def run_experiment(self, runs: list[RunSettings], output_dir: Path, experiment_id: str) -> list[RunResult]:
        """Run all plays into a new experiment folder; a failed run is recorded and the next one starts.

        Ctrl+C stops the experiment; the runs finished before stay in results.xlsx and the journal.
        """
        experiment_dir = output_dir / experiment_id
        experiment_dir.mkdir(parents=True)
        results_path = experiment_dir / RESULTS_FILE
        journal_path = output_dir / JOURNAL_FILE
        logger.info("Started experiment experiment_id=%s run_count=%s", experiment_id, len(runs))

        machine = self.environment_source.read_machine()
        results = []
        for position, settings in enumerate(runs, start=1):
            logger.info("Run %s/%s prompt=%r", position, len(runs), settings.prompt[:PROMPT_PREVIEW_LENGTH])
            result = await self.run_play(settings, experiment_dir / settings.run_id, machine)
            results.append(result)

            # Saved after every run, so a crash or Ctrl+C never loses a finished run.
            write_results(results_path, results)
            append_to_journal(journal_path, experiment_id, result)
            logger.info(
                "Run %s/%s status=%s seconds=%.1f", position, len(runs), result.status.value, result.total_seconds,
            )
        return results

    async def run_play(self, settings: RunSettings, run_dir: Path, machine: MachineInfo) -> RunResult:
        """Generate one play into its run folder and measure it; any failure is recorded instead of raised."""
        environment = self._environment(settings, machine)
        recorder = MetricsRecorder(settings.num_ctx)
        client = self.client_factory.create(settings, recorder)
        pipeline = PlayPipeline(run_dir, client, recorder, self.pdf_renderer)

        status = RunStatus.OK
        failed_stage: PipelineStage | None = None
        error_message = ""
        started_at = time.monotonic()
        try:
            await pipeline.run(settings.prompt)
        except Exception as error:
            # One broken run must not stop the experiment; the stage tells where it broke.
            status = RunStatus.FAILED
            failed_stage = recorder.current_stage
            error_message = _short_error(error)
            logger.warning("Run failed run_id=%s stage=%s error=%s", settings.run_id, failed_stage.value, error_message)
        finally:
            await client.close()
        total_seconds = time.monotonic() - started_at

        return RunResult(
            settings=settings,
            environment=environment,
            status=status,
            failed_stage=failed_stage,
            error=error_message,
            total_seconds=total_seconds,
            calls=recorder.calls,
            structure=_measure_run_folder(run_dir),
            run_dir=run_dir,
        )

    def _environment(self, settings: RunSettings, machine: MachineInfo) -> EnvironmentInfo:
        """Join the machine of the experiment with the model and the settings of the run."""
        model = self.environment_source.read_model(settings.model)
        return EnvironmentInfo(
            started_at=datetime.now().strftime(STARTED_AT_FORMAT),
            chip=machine.chip,
            ram_gb=machine.ram_gb,
            os=machine.os,
            ollama_version=machine.ollama_version,
            model=settings.model,
            parameter_size=model.parameter_size,
            quantization_level=model.quantization_level,
            digest=model.digest,
            num_ctx=settings.num_ctx,
            temperature=settings.temperature,
            thinking=self.thinking,
            kv_cache_type=machine.kv_cache_type,
            git_commit=machine.git_commit,
            git_dirty=machine.git_dirty,
            prompt=settings.prompt,
            repeat=settings.repeat,
        )


def new_experiment_id() -> str:
    """Return the id of an experiment started now, which is also the name of its folder."""
    return datetime.now().strftime(EXPERIMENT_ID_FORMAT)


def _measure_run_folder(run_dir: Path) -> StructureMetrics:
    """Count what the run saved in its folder, also when it failed half way."""
    story = JsonStoryRepository(run_dir / STORY_FILE).load()
    cast = JsonCastRepository(run_dir / CAST_FILE).load()
    return measure_structure(story, cast)


def _short_error(error: Exception) -> str:
    """Return the error type and message on one line, cut to a length that fits a table cell."""
    message = " ".join(str(error).split())
    text = f"{type(error).__name__}: {message}"
    return text[:MAX_ERROR_LENGTH]
