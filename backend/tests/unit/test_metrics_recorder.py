from unittest import TestCase

from anton.experiments.metrics import MetricsRecorder, PipelineStage, stage_totals
from anton.infrastructure.slm import ModelCallStats


def make_stats(prompt_tokens: int) -> ModelCallStats:
    """Create the statistics of a call of two seconds with the given prompt size."""
    return ModelCallStats(
        total_seconds=2.0, load_seconds=0.5, prompt_eval_seconds=0.5, eval_seconds=1.0,
        prompt_tokens=prompt_tokens, generated_tokens=40,
    )


class MetricsRecorderTest(TestCase):
    """Test how the recorder attributes model calls to the steps of the pipeline."""

    def setUp(self) -> None:
        """Create a recorder for a context window of 1000 tokens."""
        self.recorder = MetricsRecorder(num_ctx=1000)

    def test_record_after_set_stage_keeps_stage_act_and_scene(self) -> None:
        """Give the call the step that was set before it, with its speed."""
        self.recorder.set_stage(PipelineStage.SCENE_PLAN, 2, 3)

        self.recorder.record(make_stats(100))

        call = self.recorder.calls[0]
        self.assertEqual((call.index, call.stage, call.act_number, call.scene_number), (1, PipelineStage.SCENE_PLAN, 2, 3))
        self.assertEqual((call.prompt_tokens_per_second, call.generated_tokens_per_second), (200.0, 40.0))

    def test_record_prompt_at_ninety_percent_is_near_limit(self) -> None:
        """Flag a prompt that fills at least 90% of the context window, and only such a prompt."""
        self.recorder.record(make_stats(899))
        self.recorder.record(make_stats(900))

        flags = [call.near_context_limit for call in self.recorder.calls]

        self.assertEqual(flags, [False, True])

    def test_stage_totals_calls_of_two_stages_are_added_per_stage(self) -> None:
        """Add up the calls of each stage in pipeline order."""
        self.recorder.set_stage(PipelineStage.OUTLINE)
        self.recorder.record(make_stats(100))
        self.recorder.set_stage(PipelineStage.CAST)
        self.recorder.record(make_stats(100))
        self.recorder.record(make_stats(300))

        totals = stage_totals(self.recorder.calls)

        rows = [(total.stage, total.calls, total.seconds, total.prompt_tokens) for total in totals]
        self.assertEqual(rows, [(PipelineStage.CAST, 2, 4.0, 400), (PipelineStage.OUTLINE, 1, 2.0, 100)])
