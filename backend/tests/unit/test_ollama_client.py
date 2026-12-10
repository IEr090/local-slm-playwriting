from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock

from ollama import ResponseError

from anton.application.llm_schemas.character_generation import GeneratedCard
from anton.errors import SLMResponseError, SLMUnavailableError
from anton.infrastructure.slm import ModelCallStats, OllamaClient
from anton.infrastructure.slm.ollama_client import MAX_GENERATED_TOKENS, MAX_GENERATED_TOKENS_WITH_THINKING
from tests.unit.fakes import CARD


class OllamaClientErrorTest(IsolatedAsyncioTestCase):
    """Test how Ollama failures are turned into SLM errors."""

    async def asyncSetUp(self) -> None:
        """Create the client with a replaced Ollama chat call."""
        self.client = OllamaClient(model="qwen3:4b", num_ctx=1024)
        self.client.client.chat = AsyncMock()

    async def generate(self) -> GeneratedCard:
        """Generate a card with the replaced chat call."""
        return await self.client.generate("system", "user", GeneratedCard, think=False)

    async def test_returns_validated_response(self) -> None:
        """Parse the model answer into the response model."""
        self.client.client.chat.return_value = SimpleNamespace(message=SimpleNamespace(content=CARD.model_dump_json()))

        self.assertEqual(await self.generate(), CARD)

    async def test_connection_error_becomes_unavailable(self) -> None:
        """Report an unreachable Ollama server."""
        self.client.client.chat.side_effect = ConnectionError("Failed to connect to Ollama.")

        with self.assertRaises(SLMUnavailableError):
            await self.generate()

    async def test_response_error_becomes_response_error(self) -> None:
        """Keep the reason Ollama gives, e.g. a missing model."""
        self.client.client.chat.side_effect = ResponseError('{"error": "model \\"qwen3:4b\\" not found"}', 404)

        with self.assertRaisesRegex(SLMResponseError, 'model "qwen3:4b" not found'):
            await self.generate()

    async def test_invalid_answer_becomes_response_error(self) -> None:
        """Report an answer that does not match the response model."""
        self.client.client.chat.return_value = SimpleNamespace(message=SimpleNamespace(content='{"tagline": 1}'))

        with self.assertRaisesRegex(SLMResponseError, "invalid GeneratedCard"):
            await self.generate()


class OllamaClientLimitTest(IsolatedAsyncioTestCase):
    """Test the limit on the length of one answer."""

    async def limit_sent(self, thinking: bool, think: bool) -> int:
        """Return the token limit that reaches Ollama."""
        client = OllamaClient(model="qwen3:4b", num_ctx=1024, thinking=thinking)
        client.client.chat = AsyncMock(return_value=SimpleNamespace(message=SimpleNamespace(content=CARD.model_dump_json())))
        await client.generate("system", "user", GeneratedCard, think=think)
        return client.client.chat.call_args.kwargs["options"]["num_predict"]

    async def test_generate_without_thinking_sends_the_short_limit(self) -> None:
        """Cut off a looping model early when it does not think."""
        self.assertEqual(await self.limit_sent(thinking=True, think=False), MAX_GENERATED_TOKENS)

    async def test_generate_with_thinking_sends_the_long_limit(self) -> None:
        """Leave room for the thoughts when the model thinks."""
        self.assertEqual(await self.limit_sent(thinking=True, think=True), MAX_GENERATED_TOKENS_WITH_THINKING)

    async def test_generate_with_thinking_switched_off_sends_the_short_limit(self) -> None:
        """Use the short limit when thinking is switched off in the settings, even if the caller asks for it."""
        self.assertEqual(await self.limit_sent(thinking=False, think=True), MAX_GENERATED_TOKENS)


class OllamaClientThinkingTest(IsolatedAsyncioTestCase):
    """Test the thinking switch of the client."""

    async def think_sent(self, thinking: bool, think: bool) -> bool:
        """Return the think flag that reaches Ollama."""
        client = OllamaClient(model="qwen3:4b", num_ctx=1024, thinking=thinking)
        client.client.chat = AsyncMock(return_value=SimpleNamespace(message=SimpleNamespace(content=CARD.model_dump_json())))
        await client.generate("system", "user", GeneratedCard, think=think)
        return client.client.chat.call_args.kwargs["think"]

    async def test_passes_the_requested_flag(self) -> None:
        """Let the caller decide when thinking is switched on."""
        self.assertTrue(await self.think_sent(thinking=True, think=True))
        self.assertFalse(await self.think_sent(thinking=True, think=False))

    async def test_switched_off_thinking_wins(self) -> None:
        """Never think when thinking is switched off, even if the caller asks for it."""
        self.assertFalse(await self.think_sent(thinking=False, think=True))


class OllamaClientCloseTest(IsolatedAsyncioTestCase):
    """Test closing the connection to the Ollama server."""

    async def test_closes_ollama_client(self) -> None:
        """Close the underlying Ollama client."""
        client = OllamaClient(model="qwen3:4b", num_ctx=1024)
        client.client.close = AsyncMock()

        await client.close()

        client.client.close.assert_awaited_once()


class OllamaClientMetricsTest(IsolatedAsyncioTestCase):
    """Test the temperature option and the statistics the client passes to a recorder."""

    def make_client(self, temperature: float | None, recorder: Mock | None) -> OllamaClient:
        """Create a client whose replaced chat call reports durations in nanoseconds."""
        client = OllamaClient(model="qwen3:4b", num_ctx=1024, temperature=temperature, recorder=recorder)
        client.client.chat = AsyncMock(return_value=SimpleNamespace(
            message=SimpleNamespace(content=CARD.model_dump_json()),
            total_duration=3_000_000_000,
            load_duration=500_000_000,
            prompt_eval_count=120,
            prompt_eval_duration=1_000_000_000,
            eval_count=60,
            eval_duration=1_500_000_000,
        ))
        return client

    async def test_generate_with_recorder_passes_stats_in_seconds(self) -> None:
        """Pass the durations in seconds and the token counts of the call to the recorder."""
        recorder = Mock()
        client = self.make_client(None, recorder)

        await client.generate("system", "user", GeneratedCard, think=False)

        recorder.record.assert_called_once_with(ModelCallStats(
            total_seconds=3.0, load_seconds=0.5, prompt_eval_seconds=1.0, eval_seconds=1.5,
            prompt_tokens=120, generated_tokens=60,
        ))

    async def test_generate_with_temperature_sends_it_in_options(self) -> None:
        """Send the temperature only when it is set, so the model keeps its own default otherwise."""
        warm = self.make_client(0.7, None)
        default = self.make_client(None, None)

        await warm.generate("system", "user", GeneratedCard, think=False)
        await default.generate("system", "user", GeneratedCard, think=False)

        self.assertEqual(warm.client.chat.call_args.kwargs["options"], {"num_ctx": 1024, "num_predict": MAX_GENERATED_TOKENS, "temperature": 0.7})
        self.assertEqual(default.client.chat.call_args.kwargs["options"], {"num_ctx": 1024, "num_predict": MAX_GENERATED_TOKENS})
