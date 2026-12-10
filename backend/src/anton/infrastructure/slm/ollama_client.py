import logging
from typing import TypeVar

from ollama import AsyncClient, ChatResponse, ResponseError
from pydantic import BaseModel, ValidationError

from .call_recorder import CallRecorder, ModelCallStats
from .client import SLMClient
from anton.errors import SLMResponseError, SLMUnavailableError


logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# Ollama reports every duration in nanoseconds.
NANOSECONDS_PER_SECOND = 1_000_000_000
# The longest answer of one call, so that a model that loops is cut off instead of writing until the run is stopped.
# Without thinking the longest call seen was 2.7k tokens; with thinking the thoughts count as well, up to 15.9k.
MAX_GENERATED_TOKENS = 6_000
MAX_GENERATED_TOKENS_WITH_THINKING = 20_000


class OllamaClient(SLMClient):
    """Implement structured SLM generation with Ollama."""

    def __init__(
        self,
        model: str,
        num_ctx: int,
        thinking: bool = True,
        temperature: float | None = None,
        recorder: CallRecorder | None = None,
    ) -> None:
        """Initialize the client with an Ollama model name, its context window size and whether thinking is allowed.

        Args:
            temperature: The sampling temperature; None keeps the model's own default.
            recorder: Receives the statistics of every call, e.g. in an experiment; None in the application.
        """
        self.model = model
        self.num_ctx = num_ctx
        self.thinking = thinking
        self.temperature = temperature
        self.recorder = recorder
        self.client = AsyncClient()

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        think: bool,
    ) -> T:
        """Generate and validate a structured response, optionally letting the model think first.

        When thinking is switched off in the settings, the model never thinks, whatever the caller asks.
        """
        thinks = think and self.thinking
        max_tokens = MAX_GENERATED_TOKENS_WITH_THINKING if thinks else MAX_GENERATED_TOKENS
        options: dict[str, float] = {"num_ctx": self.num_ctx, "num_predict": max_tokens}
        if self.temperature is not None:
            options["temperature"] = self.temperature

        try:
            response = await self.client.chat(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": system_prompt,
                    },
                    {
                        "role": "user",
                        "content": user_prompt,
                    },
                ],
                format=response_model.model_json_schema(),
                think=thinks,
                options=options,
            )
        except ConnectionError as error:
            logger.warning("Ollama is not reachable model=%s", self.model)
            raise SLMUnavailableError("Ollama is not reachable") from error
        except ResponseError as error:
            logger.warning("Ollama returned an error model=%s status_code=%s", self.model, error.status_code)
            raise SLMResponseError(f"Ollama: {error.error}") from error

        if self.recorder is not None:
            self.recorder.record(_call_stats(response))

        try:
            return response_model.model_validate_json(response.message.content)
        except ValidationError as error:
            logger.warning(
                "Model returned an invalid response model=%s schema=%s", self.model, response_model.__name__,
            )
            raise SLMResponseError(f"{self.model} returned an invalid {response_model.__name__}") from error

    async def close(self) -> None:
        """Close the connection to the Ollama server."""
        await self.client.close()


def _call_stats(response: ChatResponse) -> ModelCallStats:
    """Take the durations and token counts Ollama reported about a chat call."""
    return ModelCallStats(
        total_seconds=_seconds(response.total_duration),
        load_seconds=_seconds(response.load_duration),
        prompt_eval_seconds=_seconds(response.prompt_eval_duration),
        eval_seconds=_seconds(response.eval_duration),
        prompt_tokens=response.prompt_eval_count or 0,
        generated_tokens=response.eval_count or 0,
    )


def _seconds(nanoseconds: int | None) -> float:
    """Turn a duration Ollama reported in nanoseconds into seconds; a missing duration counts as zero."""
    if nanoseconds is None:
        return 0.0
    return nanoseconds / NANOSECONDS_PER_SECOND
