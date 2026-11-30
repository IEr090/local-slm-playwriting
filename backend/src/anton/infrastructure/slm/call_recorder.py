from dataclasses import dataclass
from typing import Protocol


@dataclass
class ModelCallStats:
    """Represent what the model server reported about one chat call; durations are in seconds."""

    total_seconds: float
    load_seconds: float
    prompt_eval_seconds: float
    eval_seconds: float
    prompt_tokens: int
    generated_tokens: int


class CallRecorder(Protocol):
    """Define an interface that receives the statistics of every model call, e.g. to measure an experiment."""

    def record(self, stats: ModelCallStats) -> None:
        """Take the statistics of one finished model call."""
        ...
