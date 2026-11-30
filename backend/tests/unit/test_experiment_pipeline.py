from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase

from anton.experiments.metrics import MetricsRecorder, PipelineStage
from anton.experiments.pipeline import PlayPipeline
from anton.infrastructure.storage import JsonCastRepository, JsonStoryRepository
from tests.unit.experiment_fakes import make_play_responses, run_dir_files
from tests.unit.fakes import FakePdfRenderer, RecordingSLMClient


class PlayPipelineTest(IsolatedAsyncioTestCase):
    """Test the automatic pipeline that writes a whole play through the application services."""

    def setUp(self) -> None:
        """Create a run folder, a recorder and a recording fake client that writes a play of three acts."""
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.run_dir = Path(self.folder.name) / "run_001"
        self.recorder = MetricsRecorder(num_ctx=1000)
        client = RecordingSLMClient(self.recorder, *make_play_responses())
        self.pipeline = PlayPipeline(self.run_dir, client, self.recorder, FakePdfRenderer())

    async def test_run_fake_client_approves_text_of_every_act(self) -> None:
        """Go through all three acts and leave a complete play in the run folder."""
        await self.pipeline.run("A theatre director fights bankruptcy.")

        story = JsonStoryRepository(self.run_dir / "story_bible.json").load()
        statuses = [act.status for act in story.acts]
        self.assertEqual(statuses, ["text_approved", "text_approved", "text_approved"])
        self.assertTrue(story.play_complete)

    async def test_run_fake_client_records_structure_and_histories_of_every_act(self) -> None:
        """Attribute the structure and history calls to each of the three acts."""
        await self.pipeline.run("A theatre director fights bankruptcy.")

        structure_acts = []
        history_acts = set()
        for call in self.recorder.calls:
            if call.stage == PipelineStage.STRUCTURE:
                structure_acts.append(call.act_number)
            if call.stage == PipelineStage.HISTORIES:
                history_acts.add(call.act_number)
        self.assertEqual(structure_acts, [1, 2, 3])
        self.assertEqual(history_acts, {1, 2, 3})

    async def test_run_fake_client_writes_play_files_and_histories(self) -> None:
        """Save the Story Bible, the cast with histories, the play text and the PDF in the run folder."""
        await self.pipeline.run("A theatre director fights bankruptcy.")

        cast = JsonCastRepository(self.run_dir / "cast.json").load()
        self.assertEqual(run_dir_files(self.run_dir), ["The Salt House.pdf", "cast.json", "play.txt", "story_bible.json"])
        self.assertEqual(len(cast.characters[0].history), 6)
        self.assertIn("ELENA: Twenty years", (self.run_dir / "play.txt").read_text(encoding="utf-8"))
