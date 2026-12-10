"""Judge client that calls the OpenAI Chat Completions API."""

import logging
import time

import httpx

from play_eval.criterion import Criterion

logger = logging.getLogger(__name__)

API_URL = "https://api.openai.com/v1/chat/completions"
DEFAULT_MODEL = "gpt-6-luna"
DEFAULT_REASONING_EFFORT = "low"
REQUEST_TIMEOUT_SECONDS = 600.0
MAX_ATTEMPTS = 3
DEFAULT_RETRY_DELAY_SECONDS = 5.0
RETRY_STATUS_CODES = (429, 500, 502, 503, 504)


class OpenAIJudgeClient:
    """Sends one prompt per call and returns the text of the answer.

    The API key is only used in the request header and is never logged.
    Only model, messages and reasoning_effort are sent, so the request works
    for any chat model that accepts these three fields.
    """

    def __init__(
        self,
        api_key: str,
        model_name: str = DEFAULT_MODEL,
        reasoning_effort: str = DEFAULT_REASONING_EFFORT,
        http_client: httpx.Client | None = None,
        retry_delay_seconds: float = DEFAULT_RETRY_DELAY_SECONDS,
    ):
        if api_key == "":
            raise ValueError("OpenAI API key is empty")

        self.api_key = api_key
        self.model_name = model_name
        self.reasoning_effort = reasoning_effort
        self.http_client = http_client or httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS)
        self.retry_delay_seconds = retry_delay_seconds

    def complete(self, criterion: Criterion, prompt: str) -> str:
        """Ask the model one prompt and return its answer text.

        Args:
            criterion: The criterion being judged, used for logging only.
            prompt: The full filled prompt.

        Returns:
            The text of the first answer choice.

        Raises:
            RuntimeError: If the API keeps failing or returns no answer text.
        """
        logger.debug("Sending prompt criterion=%s model=%s length=%s", criterion.value, self.model_name, len(prompt))
        request_body = {
            "model": self.model_name,
            "messages": [{"role": "user", "content": prompt}],
            "reasoning_effort": self.reasoning_effort,
        }
        response_data = self._post_with_retries(request_body)

        usage = response_data.get("usage", {})
        logger.info(
            "Judge answered criterion=%s model=%s prompt_tokens=%s completion_tokens=%s",
            criterion.value,
            self.model_name,
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
        )
        return self._read_answer_text(response_data)

    def _post_with_retries(self, request_body: dict) -> dict:
        """Post the request, retrying on rate limits, server errors and timeouts."""
        headers = {"Authorization": f"Bearer {self.api_key}"}
        last_problem = ""

        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                response = self.http_client.post(API_URL, json=request_body, headers=headers)
            except httpx.TransportError as error:
                last_problem = f"network error {type(error).__name__}"
                logger.warning("OpenAI request failed attempt=%s problem=%s", attempt, last_problem)
                self._wait_before_retry(attempt)
                continue

            if response.status_code == 200:
                return response.json()

            last_problem = f"status {response.status_code}: {response.text[:300]}"
            if response.status_code not in RETRY_STATUS_CODES:
                raise RuntimeError(f"OpenAI request rejected, {last_problem}")

            logger.warning("OpenAI request failed attempt=%s problem=%s", attempt, last_problem)
            self._wait_before_retry(attempt)

        raise RuntimeError(f"OpenAI request failed after {MAX_ATTEMPTS} attempts, {last_problem}")

    def _wait_before_retry(self, attempt: int) -> None:
        """Wait longer after each failed attempt, but not after the last one."""
        if attempt < MAX_ATTEMPTS:
            time.sleep(self.retry_delay_seconds * attempt)

    def _read_answer_text(self, response_data: dict) -> str:
        """Return the answer text of the first choice."""
        choices = response_data.get("choices", [])
        if len(choices) == 0:
            raise RuntimeError("OpenAI response has no choices")

        choice = choices[0]
        if choice.get("finish_reason") != "stop":
            logger.warning("Answer did not finish normally finish_reason=%s", choice.get("finish_reason"))

        content = choice.get("message", {}).get("content")
        if not content:
            raise RuntimeError("OpenAI response has no answer text")
        return content
