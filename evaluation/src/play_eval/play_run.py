"""Data of one saved generation run that is going to be judged."""

from dataclasses import dataclass
from pathlib import Path


@dataclass
class PlayRun:
    """One run folder read from disk.

    Attributes:
        run_dir: Folder that contains play.txt and cast.json.
        experiment_name: Name of the parent folder (experiment timestamp).
        run_name: Name of the run folder, for example run_003.
        model_name: Model that generated the play, empty if unknown.
        user_prompt: The original request of the user, empty if unknown.
        play_text: Full text of the play.
        cast: Parsed cast.json.
    """

    run_dir: Path
    experiment_name: str
    run_name: str
    model_name: str
    user_prompt: str
    play_text: str
    cast: dict

    def script_id(self) -> str:
        """Return an id that is unique across experiments."""
        return f"{self.experiment_name}/{self.run_name}"
