from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from anton.infrastructure.slm import CallRecorder, ModelCallStats


# Ollama silently cuts the oldest part of a prompt that does not fit, so a prompt this close to the limit is suspect.
NEAR_CONTEXT_LIMIT_SHARE = 0.9


class PipelineStage(Enum):
    """Name the step of the automatic pipeline that a model call or a failure belongs to."""

    CAST = "cast"
    OUTLINE = "outline"
    ACTS = "acts"
    STRUCTURE = "structure"
    SCENE_PLAN = "scene_plan"
    TEXT = "text"
    HISTORIES = "histories"
    # Joining the Story Bible into the play and writing its files; no model call happens here.
    ASSEMBLY = "assembly"


class RunStatus(Enum):
    """Tell whether a run produced the whole play."""

    OK = "ok"
    FAILED = "failed"


@dataclass
class RunSettings:
    """Describe one run: one prompt of the input table with the model settings and the number of its repeat."""

    run_id: str
    prompt: str
    repeat: int
    model: str
    num_ctx: int
    temperature: float | None


@dataclass
class CallMetrics:
    """Represent one model call with the step it belonged to; durations are in seconds."""

    index: int
    stage: PipelineStage
    act_number: int | None
    scene_number: int | None
    total_seconds: float
    load_seconds: float
    prompt_eval_seconds: float
    eval_seconds: float
    prompt_tokens: int
    generated_tokens: int
    prompt_tokens_per_second: float
    generated_tokens_per_second: float
    near_context_limit: bool


@dataclass
class StageTotals:
    """Represent the model calls of one stage added up."""

    stage: PipelineStage
    calls: int
    seconds: float
    prompt_tokens: int
    generated_tokens: int


@dataclass
class EnvironmentInfo:
    """Describe the machine, the model server, the model and the code a run was made with."""

    started_at: str
    chip: str
    ram_gb: float | None
    os: str
    ollama_version: str
    model: str
    parameter_size: str
    quantization_level: str
    digest: str
    num_ctx: int
    temperature: float | None
    thinking: bool
    kv_cache_type: str
    git_commit: str
    git_dirty: bool | None
    prompt: str
    repeat: int


@dataclass
class StructureMetrics:
    """Represent what the run produced: the size of the cast, the acts, the scenes and the text."""

    characters: int = 0
    acts: int = 0
    scenes: int = 0
    places: int = 0
    history_entries: int = 0
    words: int = 0
    scenes_per_act: dict[int, int] = field(default_factory=dict)
    words_per_act: dict[int, int] = field(default_factory=dict)
    speeches_per_character: dict[str, int] = field(default_factory=dict)


@dataclass
class RunResult:
    """Represent everything measured in one run, also when it failed half way."""

    settings: RunSettings
    environment: EnvironmentInfo
    status: RunStatus
    failed_stage: PipelineStage | None
    error: str
    total_seconds: float
    calls: list[CallMetrics]
    structure: StructureMetrics
    run_dir: Path


class MetricsRecorder(CallRecorder):
    """Collect every model call of a run and attribute it to the step the pipeline set before the call."""

    def __init__(self, num_ctx: int) -> None:
        """Initialize an empty recorder for a model with the given context window size."""
        self.num_ctx = num_ctx
        self.current_stage = PipelineStage.CAST
        self.current_act: int | None = None
        self.current_scene: int | None = None
        self.calls: list[CallMetrics] = []

    def set_stage(self, stage: PipelineStage, act_number: int | None = None, scene_number: int | None = None) -> None:
        """Set the step that the following model calls belong to."""
        self.current_stage = stage
        self.current_act = act_number
        self.current_scene = scene_number

    def record(self, stats: ModelCallStats) -> None:
        """Keep one model call with the current step and its speed."""
        near_limit_tokens = self.num_ctx * NEAR_CONTEXT_LIMIT_SHARE
        call = CallMetrics(
            index=len(self.calls) + 1,
            stage=self.current_stage,
            act_number=self.current_act,
            scene_number=self.current_scene,
            total_seconds=stats.total_seconds,
            load_seconds=stats.load_seconds,
            prompt_eval_seconds=stats.prompt_eval_seconds,
            eval_seconds=stats.eval_seconds,
            prompt_tokens=stats.prompt_tokens,
            generated_tokens=stats.generated_tokens,
            prompt_tokens_per_second=_per_second(stats.prompt_tokens, stats.prompt_eval_seconds),
            generated_tokens_per_second=_per_second(stats.generated_tokens, stats.eval_seconds),
            near_context_limit=stats.prompt_tokens >= near_limit_tokens,
        )
        self.calls.append(call)


def stage_totals(calls: list[CallMetrics]) -> list[StageTotals]:
    """Add up the calls of every stage, in pipeline order; stages without calls are left out."""
    totals = []
    for stage in PipelineStage:
        stage_total = StageTotals(stage=stage, calls=0, seconds=0.0, prompt_tokens=0, generated_tokens=0)
        for call in calls:
            if call.stage != stage:
                continue
            stage_total.calls += 1
            stage_total.seconds += call.total_seconds
            stage_total.prompt_tokens += call.prompt_tokens
            stage_total.generated_tokens += call.generated_tokens
        if stage_total.calls:
            totals.append(stage_total)
    return totals


def largest_prompt_per_act(calls: list[CallMetrics]) -> dict[int, int]:
    """Return the largest prompt of every act, to show how the context grows act by act."""
    largest: dict[int, int] = {}
    for call in calls:
        if call.act_number is None:
            continue
        current = largest.get(call.act_number, 0)
        largest[call.act_number] = max(current, call.prompt_tokens)
    return largest


def total_prompt_tokens(calls: list[CallMetrics]) -> int:
    """Return the prompt tokens of all calls."""
    total = 0
    for call in calls:
        total += call.prompt_tokens
    return total


def total_generated_tokens(calls: list[CallMetrics]) -> int:
    """Return the generated tokens of all calls."""
    total = 0
    for call in calls:
        total += call.generated_tokens
    return total


def max_prompt_tokens(calls: list[CallMetrics]) -> int:
    """Return the largest prompt of all calls, zero when there were none."""
    largest = 0
    for call in calls:
        largest = max(largest, call.prompt_tokens)
    return largest


def any_near_context_limit(calls: list[CallMetrics]) -> bool:
    """Tell whether any prompt came close to the context window, so the model may have lost part of it."""
    for call in calls:
        if call.near_context_limit:
            return True
    return False


def _per_second(tokens: int, seconds: float) -> float:
    """Return tokens per second; zero when the server reported no time."""
    if seconds <= 0:
        return 0.0
    return tokens / seconds
