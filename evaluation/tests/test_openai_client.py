import json

import httpx
import pytest

from play_eval.criterion import Criterion
from play_eval.openai_client import OpenAIJudgeClient


def build_client(handler, model_name="gpt-6-luna") -> OpenAIJudgeClient:
    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    return OpenAIJudgeClient(
        api_key="test-key",
        model_name=model_name,
        reasoning_effort="low",
        http_client=http_client,
        retry_delay_seconds=0,
    )


def build_answer(content: str) -> dict:
    return {
        "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }


def test_complete_sends_model_prompt_and_key_and_returns_text():
    seen_requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        return httpx.Response(200, json=build_answer('{"facts": []}'))

    client = build_client(handler)

    answer = client.complete(Criterion.LOGIC, "judge this play")

    assert answer == '{"facts": []}'
    request = seen_requests[0]
    body = json.loads(request.content)
    assert request.headers["authorization"] == "Bearer test-key"
    assert body["model"] == "gpt-6-luna"
    assert body["messages"] == [{"role": "user", "content": "judge this play"}]
    assert body["reasoning_effort"] == "low"


def test_complete_retries_after_rate_limit_then_succeeds():
    responses = [httpx.Response(429, text="slow down"), httpx.Response(200, json=build_answer("ok"))]

    def handler(request: httpx.Request) -> httpx.Response:
        return responses.pop(0)

    client = build_client(handler)

    answer = client.complete(Criterion.LOGIC, "prompt")

    assert answer == "ok"
    assert len(responses) == 0


def test_complete_unauthorized_raises_without_retry():
    call_count = []

    def handler(request: httpx.Request) -> httpx.Response:
        call_count.append(1)
        return httpx.Response(401, text="bad key")

    client = build_client(handler)

    with pytest.raises(RuntimeError):
        client.complete(Criterion.LOGIC, "prompt")

    assert len(call_count) == 1


def test_complete_server_error_every_time_raises_after_three_attempts():
    call_count = []

    def handler(request: httpx.Request) -> httpx.Response:
        call_count.append(1)
        return httpx.Response(503, text="down")

    client = build_client(handler)

    with pytest.raises(RuntimeError):
        client.complete(Criterion.LOGIC, "prompt")

    assert len(call_count) == 3


def test_complete_empty_answer_raises_runtime_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=build_answer(""))

    client = build_client(handler)

    with pytest.raises(RuntimeError):
        client.complete(Criterion.LOGIC, "prompt")


def test_init_empty_key_raises_value_error():
    with pytest.raises(ValueError):
        OpenAIJudgeClient(api_key="")
