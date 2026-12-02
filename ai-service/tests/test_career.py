"""POST /career/explain (PB-17 / T66, T68). The LLM is always mocked: no network calls."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.chat.agent import LlmUnavailable
from app.career import explainer
from app.career.schemas import CareerExplainRequest
from app.config import Settings, get_settings
from app.main import app

BODY: dict[str, Any] = {
    "careers": [
        {"name": "Data Scientist", "matchPct": 81, "quizPct": 78, "gradePct": 88, "topTraits": ["Analytical thinking", "Attention to detail"]},
        {"name": "Software Engineer", "matchPct": 77, "quizPct": 75, "gradePct": None, "topTraits": ["Technical aptitude"]},
    ],
    "traits": [{"name": "Analytical thinking", "score": 90}],
    "completedCourses": ["CSC 101 Introduction to Programming"],
    "usesGrades": True,
}
HEADERS = {"X-Service-Key": "test-key"}


@pytest.fixture
def client_with(monkeypatch: pytest.MonkeyPatch):
    """A TestClient with the given settings; restores the shared overrides afterwards."""
    previous = dict(app.dependency_overrides)

    def make(settings: Settings) -> TestClient:
        app.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app)

    yield make
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)


def test_explain_requires_service_key(client_with) -> None:
    client = client_with(Settings(service_key="test-key"))
    assert client.post("/career/explain", json=BODY).status_code == 401
    assert client.post("/career/explain", json=BODY, headers={"X-Service-Key": "wrong"}).status_code == 401


def test_explain_validates_body(client_with) -> None:
    client = client_with(Settings(service_key="test-key"))
    bad = {**BODY, "careers": [{**BODY["careers"][0], "matchPct": 150}]}
    assert client.post("/career/explain", json=bad, headers=HEADERS).status_code == 422
    assert client.post("/career/explain", json={**BODY, "careers": []}, headers=HEADERS).status_code == 422


def test_explain_without_llm_key_returns_fallback(client_with) -> None:
    client = client_with(Settings(service_key="test-key", gemini_api_key=""))
    res = client.post("/career/explain", json=BODY, headers=HEADERS)
    assert res.status_code == 200
    assert res.json() == {
        "explanation": "Your strongest match is Data Scientist (81%), driven mostly by Analytical thinking and Attention to "
        "detail. You also fit Software Engineer (77%).",
        "source": "fallback",
    }


def test_explain_uses_llm_text(client_with, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, str] = {}

    def fake_llm(settings: Settings, system: str, prompt: str) -> str:
        seen["system"], seen["prompt"] = system, prompt
        return "  You love finding patterns in data.  "

    monkeypatch.setattr(explainer, "call_gemini", fake_llm)
    client = client_with(Settings(service_key="test-key", gemini_api_key="test-only", gemini_free_tier_confirmed=True))

    res = client.post("/career/explain", json=BODY, headers=HEADERS)

    assert res.json() == {"explanation": "You love finding patterns in data.", "source": "llm"}
    assert '"matchPct": 81' in seen["prompt"]
    assert "CSC 101" in seen["prompt"]
    assert "never change the ranking" in seen["system"]


def test_explain_llm_error_falls_back() -> None:
    def failing(settings: Settings, system: str, prompt: str) -> str:
        raise LlmUnavailable("Model unavailable.")

    result = explainer.explain(CareerExplainRequest.model_validate(BODY), Settings(gemini_api_key="test-only", gemini_free_tier_confirmed=True), llm=failing)
    assert result.source == "fallback"


def test_explain_empty_llm_answer_falls_back() -> None:
    result = explainer.explain(CareerExplainRequest.model_validate(BODY), Settings(gemini_api_key="test-only", gemini_free_tier_confirmed=True), llm=lambda *_: None)
    assert result.source == "fallback"
