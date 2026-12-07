from unittest import TestCase

from anton.application.mappers.play_context import play_context
from anton.domain.models import (
    Act, Cast, Character, CharacterHistoryEntry, Outline, Place, Relationship, Scene, StoryBible,
)


def make_character(character_id: str, name: str) -> Character:
    """Create a character with a short profile."""
    return Character(
        id=character_id, name=name, surname="Hale", age=40, gender=None, nationality_background="",
        appearance="", occupation_social_role="", personality="Proud.", biography="Born on the island.",
        dramatic_role=None, dramatic_role_description="", goal="Win.", motivation="", fear_weakness="",
        internal_conflict="", character_arc="", relationships=[],
    )


def make_story() -> StoryBible:
    """Create a Story Bible with an outline, two acts and one planned scene."""
    outline = Outline(
        title="The Salt House", premise="P", genre="drama", tone="Cold", time_and_world="1920s",
        central_conflict="C", synopsis="The whole story.",
    )
    planned = Scene(number=1, place_id="kitchen", place_notes="", character_ids=[], what_happens="They argue.", planned=True)
    unplanned = Scene(number=2, place_id="kitchen", place_notes="", character_ids=[], what_happens="Short idea.")
    acts = [
        Act(number=1, summary="First.", dramatic_function="setup", scenes=[planned, unplanned]),
        Act(number=2, summary="Second.", dramatic_function="resolution"),
    ]
    places = [Place(id="kitchen", name="Kitchen", description="", significance="")]
    return StoryBible(outline=outline, acts=acts, places=places)


class PlayContextTest(TestCase):
    """Test collecting everything known about the play."""

    def test_play_context_whole_story_contains_outline_with_synopsis(self) -> None:
        context = play_context(make_story(), Cast(characters=[], cards={}))

        self.assertEqual(context["outline"]["synopsis"], "The whole story.")

    def test_play_context_acts_lists_every_act_and_only_planned_scenes(self) -> None:
        context = play_context(make_story(), Cast(characters=[], cards={}))

        self.assertEqual([act["number"] for act in context["acts"]], [1, 2])
        self.assertEqual(
            context["acts"][0]["scenes"], [{"number": 1, "place": "Kitchen", "what_happens": "They argue."}],
        )
        self.assertNotIn("scenes", context["acts"][1])

    def test_play_context_cast_has_full_profile_without_ids(self) -> None:
        cast = Cast(characters=[make_character("a", "Margit")], cards={})

        context = play_context(make_story(), cast)

        self.assertEqual(context["cast"][0]["biography"], "Born on the island.")
        self.assertNotIn("id", context["cast"][0])

    def test_play_context_relationships_use_names_and_drop_unknown_ids(self) -> None:
        margit = make_character("a", "Margit")
        margit.relationships = [
            Relationship(character_id="b", description="Sister."),
            Relationship(character_id="gone", description="Nobody."),
        ]
        cast = Cast(characters=[margit, make_character("b", "Elias")], cards={})

        context = play_context(make_story(), cast)

        self.assertEqual(context["cast"][0]["relationships"], [{"with": "Elias Hale", "description": "Sister."}])

    def test_play_context_history_is_written_as_text(self) -> None:
        margit = make_character("a", "Margit")
        margit.history = [CharacterHistoryEntry(act_number=1, scene_number=2, change="Burns the logbook.")]

        context = play_context(make_story(), Cast(characters=[margit], cards={}))

        self.assertEqual(context["cast"][0]["history"], ["Act 1, scene 2: Burns the logbook."])
