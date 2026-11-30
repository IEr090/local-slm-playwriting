from pathlib import Path

from pydantic import BaseModel

from anton.application.llm_schemas.act_generation import GeneratedAct, GeneratedActs
from anton.application.llm_schemas.outline_generation import GeneratedOutline
from anton.application.llm_schemas.scene_generation import GeneratedActScene, GeneratedActStructure, GeneratedScenePlan
from anton.application.llm_schemas.text_generation import (
    GeneratedHistory,
    GeneratedHistoryEntry,
    GeneratedLine,
    GeneratedSceneText,
)
from anton.errors import SLMUnavailableError
from anton.experiments.environment import MachineInfo, ModelInfo
from anton.experiments.metrics import RunSettings
from anton.infrastructure.slm import CallRecorder, SLMClient
from tests.unit.fakes import CARD, FailingSLMClient, RecordingSLMClient, make_generated_cast
from tests.unit.test_story_models import make_outline


def make_play_responses() -> list[BaseModel]:
    """Create one answer per response model, enough to write a whole play of three acts with two scenes each."""
    return [
        make_generated_cast(),
        CARD,
        GeneratedOutline(**make_outline().model_dump()),
        GeneratedActs([
            GeneratedAct(summary="Elena learns the theatre is bankrupt.", dramatic_function="setup"),
            GeneratedAct(summary="Elena sells her own house to pay the debts.", dramatic_function="climax"),
            GeneratedAct(summary="The theatre opens again without her.", dramatic_function="resolution"),
        ]),
        GeneratedActStructure(new_places=[], scenes=[
            GeneratedActScene(place="The foyer", characters=["Elena Weiss"], what_happens="Elena reads a letter."),
            GeneratedActScene(place="The stage", characters=["Elena Weiss"], what_happens="Elena talks to the dark."),
        ]),
        GeneratedScenePlan(
            place_notes="Dust sheets cover the seats.",
            what_happens=(
                "Elena tears open the envelope from the bank with trembling hands. She reads the figure twice. "
                "She folds the paper into a tiny square, hides it in her glove and calls the cleaner by name. "
                "Nobody answers, and the empty hall swallows her voice."
            ),
        ),
        GeneratedSceneText(lines=[
            GeneratedLine(character="", parenthetical="", text="Evening. One lamp burns."),
            GeneratedLine(character="Elena", parenthetical="", text="Twenty years, and it ends with a letter."),
            GeneratedLine(character="Elena", parenthetical="quietly", text="Not tonight. Not yet."),
        ]),
        GeneratedHistory(entries=[GeneratedHistoryEntry(character="Elena Weiss", change="Learns the theatre is lost.")]),
    ]


def make_run_settings(run_id: str = "run_001") -> RunSettings:
    """Create the settings of one run with the default temperature."""
    return RunSettings(run_id=run_id, prompt="A theatre director fights bankruptcy.", repeat=1, model="qwen3:4b", num_ctx=1000, temperature=None)


class PreparedClientFactory:
    """Create a recording fake client per run, or a failing one for the run ids it is told to fail."""

    def __init__(self, failing_run_ids: set[str]) -> None:
        """Initialize the factory with the runs whose client fails on every call."""
        self.failing_run_ids = failing_run_ids

    def create(self, settings: RunSettings, recorder: CallRecorder) -> SLMClient:
        """Return a failing client for a failing run and a client that writes a whole play otherwise."""
        if settings.run_id in self.failing_run_ids:
            return FailingSLMClient(SLMUnavailableError("Ollama is not reachable"))
        return RecordingSLMClient(recorder, *make_play_responses())


class FakeEnvironment:
    """Return a fixed machine and model instead of asking the system, git and Ollama."""

    def read_machine(self) -> MachineInfo:
        """Return a fixed machine."""
        return MachineInfo(
            chip="Apple M1 Pro", ram_gb=16.0, os="macOS", ollama_version="0.9.0",
            kv_cache_type="default", git_commit="abc123", git_dirty=False,
        )

    def read_model(self, model: str) -> ModelInfo:
        """Return fixed model details."""
        return ModelInfo(parameter_size="4.0B", quantization_level="Q4_K_M", digest="sha256:1")


def run_dir_files(run_dir: Path) -> list[str]:
    """Return the names of the files directly in a run folder, sorted."""
    names = []
    for path in run_dir.iterdir():
        if path.is_file():
            names.append(path.name)
    return sorted(names)
