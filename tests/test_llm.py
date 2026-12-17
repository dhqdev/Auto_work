import json

import httpx
import pytest
from pydantic import BaseModel

from autowork.config import LLMSettings
from autowork.llm import LLM, BudgetExceeded, LLMAuthError, LLMCreditError, extract_json, strict_schema


class Answer(BaseModel):
    name: str
    items: list[str]


def make(handler) -> LLM:
    return LLM(LLMSettings(), key="sk-or-test", transport=httpx.MockTransport(handler), sleep=lambda seconds: None)


def completion(content: str = "", cost: float = 0.002, tool_calls=None) -> dict:
    message = {"role": "assistant", "content": content}
    if tool_calls:
        message["tool_calls"] = tool_calls
    return {"id": "gen-1", "choices": [{"message": message, "finish_reason": "stop"}], "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": cost}}


def test_chat_sends_key_title_and_counts_cost():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        seen["title"] = request.headers["x-title"]
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=completion("olá"))

    llm = make(handler)
    message = llm.chat("deepseek/deepseek-v4.1-flash", [{"role": "user", "content": "oi"}])
    assert message["content"] == "olá"
    assert seen["auth"] == "Bearer sk-or-test"
    assert seen["title"] == "Auto_work"
    assert seen["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert seen["body"]["model"] == "deepseek/deepseek-v4.1-flash"
    assert llm.usage.cost == pytest.approx(0.002)


def test_retries_when_busy_then_succeeds():
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(429, json={"error": {"message": "rate limited"}}, headers={"retry-after": "1"})
        return httpx.Response(200, json=completion("ok"))

    assert make(handler).chat("m", [])["content"] == "ok"
    assert len(calls) == 3


def test_auth_and_credit_errors_are_explained():
    with pytest.raises(LLMAuthError):
        make(lambda request: httpx.Response(401, json={})).chat("m", [])
    with pytest.raises(LLMCreditError):
        make(lambda request: httpx.Response(402, json={})).chat("m", [])


def test_missing_key_is_reported(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(LLMAuthError, match="OPENROUTER_API_KEY"):
        LLM(LLMSettings())


def test_json_falls_back_when_schema_format_is_refused():
    formats = []

    def handler(request):
        body = json.loads(request.content)
        kind = (body.get("response_format") or {}).get("type")
        formats.append(kind)
        if kind == "json_schema":
            return httpx.Response(400, json={"error": {"message": "response_format not supported"}})
        return httpx.Response(200, json=completion('```json\n{"name": "Ana", "items": ["a", "b"]}\n```'))

    answer = make(handler).json("m", "sys", "user", Answer)
    assert answer == Answer(name="Ana", items=["a", "b"])
    assert formats == ["json_schema", "json_object"]


def test_provider_error_inside_200_is_retried():
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(200, json={"error": {"message": "upstream timeout", "code": 502}})
        return httpx.Response(200, json=completion("ok"))

    assert make(handler).chat("m", [])["content"] == "ok"


def test_budget_stops_calls():
    llm = make(lambda request: httpx.Response(200, json=completion("ok", cost=0.3)))
    llm.budget = 0.5
    llm.chat("m", [])
    llm.chat("m", [])
    with pytest.raises(BudgetExceeded):
        llm.chat("m", [])


def test_strict_schema_closes_objects():
    schema = strict_schema(Answer.model_json_schema())
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"name", "items"}


def test_extract_json_from_text():
    assert extract_json('Aqui está: {"a": 1} pronto') == {"a": 1}
