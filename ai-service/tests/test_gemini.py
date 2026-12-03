"""Exercise the production SDK and FastAPI routes using an in-process HTTP transport."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from google import genai

from app.config import GEMINI_MODEL, Settings, get_settings
from app.deps import get_api_factory
from app.main import app
from tests.fakes import FakeSisApi
from tests.test_career import BODY as CAREER_REQUEST

HEADERS = {"X-Service-Key": "test-service", "Authorization": "Bearer student-only"}


@pytest.fixture
def provider(monkeypatch):
    sdk_client = genai.Client
    requests = []
    replies = []
    sis = FakeSisApi({"student-only": {"/api/schedule/my": {"items": ["Monday"]}}})

    def respond(request):
        assert request.url.host == "generativelanguage.googleapis.com"
        assert request.url.path.endswith(f"/models/{GEMINI_MODEL}:generateContent")
        assert request.headers.get("x-goog-api-key") == "dummy-test-key"
        assert b"student-only" not in request.content
        requests.append(json.loads(request.content))
        result = replies.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    def offline_client(**kwargs):
        assert kwargs["enterprise"] is False
        assert kwargs["http_options"].retry_options.attempts == 1
        kwargs["http_options"].httpx_client = httpx.Client(transport=httpx.MockTransport(respond))
        return sdk_client(**kwargs)

    monkeypatch.setattr(genai, "Client", offline_client)
    monkeypatch.setitem(app.dependency_overrides, get_settings, lambda: Settings(
        service_key="test-service", gemini_api_key="dummy-test-key", gemini_free_tier_confirmed=True,
    ))
    monkeypatch.setitem(app.dependency_overrides, get_api_factory, lambda: sis.factory)
    with TestClient(app) as client:
        yield client, requests, replies, sis


def candidate(*parts, finish="STOP"):
    return httpx.Response(200, json={
        "candidates": [{"content": {"role": "model", "parts": list(parts)}, "finishReason": finish}],
    })


def test_gemini_tools_preserve_signatures_ids_student_scope_and_history(provider):
    client, sent, replies, sis = provider
    call = {"thoughtSignature": "YWJj", "functionCall": {"id": "one", "name": "get_my_schedule", "args": {}}}
    replies.extend([candidate(call), candidate({"text": "Private reasoning", "thought": True}, {"text": "Monday."})])
    response = client.post("/chat", headers=HEADERS, json={
        "message": "Which day?", "history": [{"role": "user", "content": "My schedule?"}, {"role": "assistant", "content": "This term?"}],
    })
    assert response.json() == {"answer": "Monday.", "tools_used": ["get_my_schedule"]}
    assert sis.calls == [("/api/schedule/my", "Bearer student-only")]
    assert [turn["role"] for turn in sent[0]["contents"]] == ["user", "model", "user"]
    assert sent[0]["systemInstruction"]["parts"][0]["text"]
    assert len(sent[0]["tools"][0]["functionDeclarations"]) == 8
    assert sent[1]["contents"][-2]["parts"] == [call]
    result = sent[1]["contents"][-1]["parts"][0]["functionResponse"]
    assert (result["name"], result["id"]) == ("get_my_schedule", "one")
    assert json.loads(result["response"]["output"]) == {"items": ["Monday"]}


def test_tutor_and_career_use_model_text_without_tools(provider):
    client, sent, replies, sis = provider
    replies.extend([candidate({"text": "A stack removes its newest item first."}), candidate({"text": "Your analytical score fits data science."})])
    tutor = client.post("/chat", headers=HEADERS, json={
        "message": "Explain stacks", "mode": "tutor", "course": {"code": "CSC 210", "name": "Data Structures"},
    })
    assert tutor.json() == {"answer": "A stack removes its newest item first.", "tools_used": []}
    assert "CSC 210" in sent[0]["systemInstruction"]["parts"][0]["text"]
    career = client.post("/career/explain", headers=HEADERS, json=CAREER_REQUEST)
    assert career.json() == {"explanation": "Your analytical score fits data science.", "source": "llm"}
    assert all("tools" not in request for request in sent)
    assert sis.calls == []


@pytest.mark.parametrize("provider_reply,status", [
    (httpx.Response(429, json={"error": {"message": "resource exhausted"}}), 429),
    (httpx.Response(403, json={"error": {"message": "denied"}}), 503),
    (httpx.Response(500, json={"error": {"message": "unavailable"}}), 502),
    (httpx.ReadTimeout("timeout"), 502),
    (httpx.Response(200, text="invalid json"), 502),
    (httpx.Response(200, json={"candidates": []}), 502),
    (candidate({"text": "incomplete"}, finish="MAX_TOKENS"), 502),
])
def test_provider_failures_are_safe_and_never_retry(provider, provider_reply, status):
    client, sent, replies, _ = provider
    replies.append(provider_reply)
    res = client.post("/chat", headers=HEADERS, json={"message": "Hello"})
    assert res.status_code == status
    assert "dummy-test-key" not in res.text
    assert len(sent) == 1


def test_safety_refusal_and_quota_use_labelled_career_fallback(provider):
    client, _, replies, _ = provider
    for reply in [candidate(finish="SAFETY"), httpx.Response(429, json={"error": {"message": "quota"}})]:
        replies.append(reply)
        res = client.post("/career/explain", headers=HEADERS, json=CAREER_REQUEST)
        assert res.status_code == 200
        assert res.json()["source"] == "fallback"
        assert "Data Scientist" in res.json()["explanation"]


def unavailable():
    return httpx.Response(503, json={"error": {"status": "UNAVAILABLE", "message": "Service unavailable"}})


def test_tutor_recovers_after_two_503s(provider, monkeypatch):
    client, sent, replies, _ = provider
    delays = []
    monkeypatch.setattr("app.gemini.time.sleep", delays.append)
    replies.extend([unavailable(), unavailable(), candidate({"text": "A stack is last-in, first-out."})])
    result = client.post("/chat", headers=HEADERS, json={
        "mode": "tutor", "course": {"code": "CSC 210", "name": "Data Structures"}, "message": "Explain stacks",
    })
    assert result.json()["answer"] == "A stack is last-in, first-out."
    assert len(sent) == 3 and sent[0] == sent[1] == sent[2]
    assert len(delays) == 2 and 1 <= delays[0] <= 1.5 and 2 <= delays[1] <= 2.5


def test_chat_retry_budget_is_shared_across_tool_rounds(provider, monkeypatch):
    client, sent, replies, sis = provider
    monkeypatch.setattr("app.gemini.time.sleep", lambda _: None)
    call = {"functionCall": {"id": "one", "name": "get_my_schedule", "args": {}}}
    replies.extend([unavailable(), candidate(call), unavailable(), unavailable()])
    result = client.post("/chat", headers=HEADERS, json={"message": "My schedule?"})
    assert result.status_code == 502
    assert len(sent) == 4
    assert sis.calls == [("/api/schedule/my", "Bearer student-only")]


def test_career_keeps_single_attempt_on_503(provider):
    client, sent, replies, _ = provider
    replies.append(unavailable())
    result = client.post("/career/explain", headers=HEADERS, json=CAREER_REQUEST)
    assert result.json()["source"] == "fallback"
    assert len(sent) == 1


@pytest.mark.parametrize("key,confirmed", [("", True), ("dummy-test-key", False)])
def test_no_provider_requests_without_key_and_quota_confirmation(provider, monkeypatch, key, confirmed):
    client, sent, _, _ = provider
    monkeypatch.setitem(app.dependency_overrides, get_settings, lambda: Settings(
        service_key="test-service", gemini_api_key=key, gemini_free_tier_confirmed=confirmed,
    ))
    assert client.post("/chat", headers=HEADERS, json={"message": "Hello"}).status_code == 503
    assert client.post("/career/explain", headers=HEADERS, json=CAREER_REQUEST).json()["source"] == "fallback"
    assert sent == []
