from anton.application.mappers.script_parser import parse_script_blocks
from anton.domain.models import BlockKind, Cast, StoryBible
from anton.experiments.metrics import StructureMetrics


def measure_structure(story: StoryBible | None, cast: Cast | None) -> StructureMetrics:
    """Count what a run produced so far; a run that failed early has no Story Bible or no cast yet."""
    metrics = StructureMetrics()

    if cast is not None:
        metrics.characters = len(cast.characters)
        for character in cast.characters:
            metrics.history_entries += len(character.history)

    if story is None:
        return metrics

    metrics.acts = len(story.acts)
    metrics.places = len(story.places)
    for act in story.acts:
        act_words = 0
        for scene_text in act.scene_texts:
            act_words += len(scene_text.text.split())
        metrics.scenes += len(act.scenes)
        metrics.words += act_words
        metrics.scenes_per_act[act.number] = len(act.scenes)
        metrics.words_per_act[act.number] = act_words
        _count_speeches(act.text, metrics.speeches_per_character)
    return metrics


def _count_speeches(act_text: str, speeches_per_character: dict[str, int]) -> None:
    """Add the speeches of the act text to the count of every speaker, as the script parser reads them."""
    for block in parse_script_blocks(act_text):
        if block.kind != BlockKind.SPEECH:
            continue
        current = speeches_per_character.get(block.speaker, 0)
        speeches_per_character[block.speaker] = current + 1
