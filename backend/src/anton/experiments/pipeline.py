import logging
import time
from pathlib import Path

from anton.application.agents.act_chat import ActChat
from anton.application.agents.acts_target import ActsTarget
from anton.application.agents.character_target import CharacterTarget
from anton.application.agents.chat_edit_agent import ChatEditAgent, create_checkpointer
from anton.application.agents.outline_target import OutlineTarget
from anton.application.character_service import CharacterService
from anton.application.play_service import PlayService
from anton.application.scene_planner import ScenePlanner
from anton.application.scene_service import SceneService
from anton.application.scene_writer import SceneWriter
from anton.application.story_service import StoryService
from anton.application.text_service import TextService
from anton.domain.models import Play
from anton.experiments.metrics import MetricsRecorder, PipelineStage
from anton.infrastructure.pdf import PdfRenderer
from anton.infrastructure.slm import SLMClient
from anton.infrastructure.storage import JsonCastRepository, JsonStoryRepository


logger = logging.getLogger(__name__)

# The same file names as the application uses in its data directory, so the UI can open a run.
STORY_FILE = "story_bible.json"
CAST_FILE = "cast.json"
CHATS_FOLDER = "chats"
PLAY_TEXT_FILE = "play.txt"


class PlayPipeline:
    """Generate a whole play from one idea through the application services, approving every step by itself.

    The services work on the JSON files of the run folder, as the application does on its data directory.
    """

    def __init__(
        self, run_dir: Path, client: SLMClient, recorder: MetricsRecorder, pdf_renderer: PdfRenderer,
    ) -> None:
        """Build the services of the application on the files of the run folder and the run's model client."""
        self.run_dir = run_dir
        self.recorder = recorder
        self.story_repository = JsonStoryRepository(run_dir / STORY_FILE)
        self.cast_repository = JsonCastRepository(run_dir / CAST_FILE)

        # The runner never chats, but the services need their agents, built as in api/dependencies.py.
        character_agent = ChatEditAgent(client, CharacterTarget(), create_checkpointer(self._chat_file("characters")))
        outline_agent = ChatEditAgent(client, OutlineTarget(), create_checkpointer(self._chat_file("outline")))
        acts_agent = ChatEditAgent(client, ActsTarget(), create_checkpointer(self._chat_file("acts")))
        act_chat = ActChat(client, create_checkpointer(self._chat_file("acts-pages")))

        self.characters = CharacterService(client, self.cast_repository, character_agent)
        self.story = StoryService(self.story_repository, self.cast_repository, outline_agent, acts_agent, act_chat)
        self.scenes = SceneService(self.story_repository, self.cast_repository, act_chat, ScenePlanner(client))
        self.text = TextService(self.story_repository, self.cast_repository, act_chat, SceneWriter(client))
        self.play = PlayService(self.story_repository, self.cast_repository, pdf_renderer)
        self.stage_started_at = time.monotonic()

    async def run(self, prompt: str) -> None:
        """Go from the idea to the approved text of every act and write the assembled play into the run folder."""
        # 1) Cast
        self._begin(PipelineStage.CAST)
        await self.characters.generate_cast(prompt)
        self._finish()

        # 2) Outline
        self._begin(PipelineStage.OUTLINE)
        await self.story.start_play(prompt)
        await self.story.generate_outline()
        self._finish()

        # 3) Acts
        self._begin(PipelineStage.ACTS)
        story = await self.story.generate_acts()
        self.story.approve_acts()
        self._finish()

        # 4) Every act in order: an act can only be opened once the text of the act before it is approved
        for act in story.acts:
            await self._build_act(act.number)

        # 5) The whole play
        self._begin(PipelineStage.ASSEMBLY)
        self._write_play()
        self._finish()

    async def _build_act(self, number: int) -> None:
        """Build the structure, the plan of every scene, the text and the histories of one act."""
        self._begin(PipelineStage.STRUCTURE, number)
        story = await self.scenes.generate_structure(number)
        self.scenes.approve_structure(number)
        self._finish()

        act = story.acts[number - 1]
        for scene in act.scenes:
            self._begin(PipelineStage.SCENE_PLAN, number, scene.number)
            await self.scenes.plan_scene(number, scene.number)
            self.scenes.approve_scene(number, scene.number)
            self._finish()

        self._begin(PipelineStage.TEXT, number)
        await self.text.generate_text(number)
        self._finish()

        # Approving the text asks the model what every scene changed for its characters.
        self._begin(PipelineStage.HISTORIES, number)
        await self.text.approve_text(number)
        self._finish()

    def _write_play(self) -> None:
        """Write the assembled play as text and, when the renderer manages it, as a PDF."""
        play = self.play.get_play()
        (self.run_dir / PLAY_TEXT_FILE).write_text(play_text(play), encoding="utf-8")

        try:
            file_name, pdf_bytes = self.play.export_pdf()
        except Exception as error:
            # The PDF is an extra; the text of the play is the result of the run.
            logger.warning("Could not export the play to PDF error=%s", error)
            return
        (self.run_dir / file_name).write_bytes(pdf_bytes)

    def _begin(self, stage: PipelineStage, act_number: int | None = None, scene_number: int | None = None) -> None:
        """Tell the recorder which step the next model calls belong to and start the step's clock."""
        self.recorder.set_stage(stage, act_number, scene_number)
        self.stage_started_at = time.monotonic()
        logger.info("Stage %s", _stage_label(stage, act_number, scene_number))

    def _finish(self) -> None:
        """Print how long the current step took."""
        seconds = time.monotonic() - self.stage_started_at
        label = _stage_label(self.recorder.current_stage, self.recorder.current_act, self.recorder.current_scene)
        logger.info("Finished %s seconds=%.1f", label, seconds)

    def _chat_file(self, name: str) -> Path:
        """Return the file of one store of conversations, where the application keeps it too."""
        return self.run_dir / CHATS_FOLDER / f"{name}.pickle"


def play_text(play: Play) -> str:
    """Write the assembled play as plain text: the title, the cast and every scene of every act."""
    parts = [play.title.upper(), f"{play.genre}. {play.premise}", play.time_and_world, "CHARACTERS"]
    for member in play.cast:
        parts.append(f"{member.name}: {member.description}")

    for act in play.acts:
        parts.append(f"ACT {act.number}")
        for scene in act.scenes:
            heading = f"SCENE {scene.number}. {scene.place_name}"
            if scene.place_notes:
                heading = f"{heading} ({scene.place_notes})"
            parts.append(heading)
            parts.append(scene.text)
    return "\n\n".join(parts) + "\n"


def _stage_label(stage: PipelineStage, act_number: int | None, scene_number: int | None) -> str:
    """Return the stage with its act and scene for the progress lines, e.g. "scene_plan act=2 scene=3"."""
    label = stage.value
    if act_number is not None:
        label = f"{label} act={act_number}"
    if scene_number is not None:
        label = f"{label} scene={scene_number}"
    return label
