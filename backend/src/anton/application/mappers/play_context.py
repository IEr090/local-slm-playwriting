from anton.application.mappers.scene_mapper import full_name
from anton.domain.models import Act, Cast, Character, StoryBible


def play_context(story: StoryBible, cast: Cast) -> dict:
    """Collect everything known about the play: the whole outline, all acts with their scene plans and all characters."""
    context: dict = {"cast": _cast_context(cast)}
    if story.outline is not None:
        context["outline"] = story.outline.model_dump()
    context["acts"] = _acts_context(story)
    return context


def _acts_context(story: StoryBible) -> list[dict]:
    """Return every act with its summary and, once the scenes are planned, what happens in each scene."""
    places = {}
    for place in story.places:
        places[place.id] = place.name

    acts = []
    for act in story.acts:
        item = {
            "number": act.number,
            "dramatic_function": act.dramatic_function,
            "summary": act.summary,
        }
        scenes = _scenes_context(act, places)
        if scenes:
            item["scenes"] = scenes
        acts.append(item)
    return acts


def _scenes_context(act: Act, places: dict[str, str]) -> list[dict]:
    """Return the planned scenes of an act; a scene that has no plan yet says nothing about the play."""
    scenes = []
    for scene in act.scenes:
        if not scene.planned:
            continue
        scenes.append({
            "number": scene.number,
            "place": places.get(scene.place_id, ""),
            "what_happens": scene.what_happens,
        })
    return scenes


def _cast_context(cast: Cast) -> list[dict]:
    """Return the full profile of every character, with the names of the people they know instead of ids."""
    names = {}
    for character in cast.characters:
        names[character.id] = full_name(character)

    characters = []
    for character in cast.characters:
        characters.append(_character_context(character, names))
    return characters


def _character_context(character: Character, names: dict[str, str]) -> dict:
    """Return the profile of one character as the model reads it: no ids, relationships by name, history as text."""
    profile = character.model_dump(exclude={"id", "relationships", "history"})

    relationships = []
    for relationship in character.relationships:
        other = names.get(relationship.character_id)
        if other is None:
            continue
        relationships.append({"with": other, "description": relationship.description})
    profile["relationships"] = relationships

    changes = []
    for entry in character.history:
        changes.append(f"Act {entry.act_number}, scene {entry.scene_number}: {entry.change}")
    profile["history"] = changes
    return profile
