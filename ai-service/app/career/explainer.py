"""Career explanation (PB-17 / T66): the LLM writes why the top careers fit; a built-in text is used when it can't.

The ranking is decided by the .NET rules (CareerScoring). The model only explains it, from the scores it is given.
"""

import json
import logging
from collections.abc import Callable
from typing import Any

from app.career.schemas import CareerExplainRequest, CareerExplainResponse
from app.chat.agent import LlmNotConfigured, LlmUnavailable
from app.config import Settings
from app.gemini import GeminiLlm

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a friendly career advisor at Antonine University. A rule-based system has already matched a student to "
    "their top careers. Explain in 3 to 5 short sentences, in plain English and second person, why these careers fit, "
    "using only the scores, traits and courses you are given. Mention the best match first. Never invent grades, "
    "courses or facts, never change the ranking or the percentages, and don't give a heading or a list. "
    "Do not include any XML tags in your answer."
)

LlmCall = Callable[[Settings, str, str], str | None]


def build_prompt(request: CareerExplainRequest) -> str:
    """Compact JSON for the model: no personal data is ever in the request."""
    data: dict[str, Any] = {
        "topCareers": [
            {
                "name": c.name,
                "matchPct": c.match_pct,
                "fromQuizPct": c.quiz_pct,
                "fromGradesPct": c.grade_pct,
                "strongestTraits": c.top_traits,
            }
            for c in request.careers
        ],
        "traitScores": {t.name: t.score for t in request.traits},
        "passedCourses": request.completed_courses,
        "gradesUsed": request.uses_grades,
    }
    return (
        "Scores combine the career assessment (about 70%) with grades in related courses (about 30%) when grades exist.\n"
        f"Student data:\n{json.dumps(data, ensure_ascii=False)}\n\nWrite the explanation."
    )


def fallback_text(request: CareerExplainRequest) -> str:
    best = request.careers[0]
    text = f"Your strongest match is {best.name} ({best.match_pct}%)"
    text += f", driven mostly by {_join(best.top_traits)}." if best.top_traits else "."
    others = [f"{c.name} ({c.match_pct}%)" for c in request.careers[1:]]
    if others:
        text += f" You also fit {_join(others)}."
    return text


def _join(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return f"{', '.join(items[:-1])} and {items[-1]}"


def call_gemini(settings: Settings, system: str, prompt: str) -> str | None:
    reply = GeminiLlm(settings).create(system, [{"role": "user", "content": prompt}], [])
    return reply.text if reply.stop_reason == "end_turn" else None


def explain(request: CareerExplainRequest, settings: Settings, llm: LlmCall | None = None) -> CareerExplainResponse:
    """Never raises because of the LLM: no key, an API error or an empty answer all give the built-in text."""
    if settings.gemini_free_tier_confirmed and settings.gemini_api_key.get_secret_value().strip():
        try:
            text = (llm or call_gemini)(settings, SYSTEM_PROMPT, build_prompt(request))
            if text and text.strip():
                return CareerExplainResponse(explanation=text.strip(), source="llm")
        except (LlmNotConfigured, LlmUnavailable) as e:
            logger.warning("Career explanation LLM call failed: %s", type(e).__name__)
    return CareerExplainResponse(explanation=fallback_text(request), source="fallback")
