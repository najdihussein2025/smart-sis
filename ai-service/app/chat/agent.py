"""LLM loop with tool calling (PROJECT.md §6.2 chat flow).

The .NET API sends the message, recent history and the student's own JWT. In assistant mode the model may call the tools
in tools.py, each of which calls the .NET API with that JWT, and search the knowledge base. In tutor mode it gets a
separate prompt and no tools: it only explains concepts of the chosen course.
"""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.chat.prompts import GRADED_WORK_GUARD, SYSTEM_PROMPT, tutor_prompt
from app.chat.tools import TOOL_DEFINITIONS, Searcher, run_tool
from app.clients.sis_api import SisApiClient
from app.schemas import ChatRequest, ChatResponse

log = logging.getLogger(__name__)


class LlmNotConfigured(Exception):
    """No LLM API key: /chat answers 503."""


class LlmUnavailable(Exception):
    """The LLM provider failed (network, rate limit, outage): /chat answers 502."""


class FreeQuotaUnavailable(LlmUnavailable):
    """The configured project has reached a Gemini quota limit."""


@dataclass
class ToolCall:
    id: str | None
    name: str
    input: dict[str, Any]


@dataclass
class LlmReply:
    stop_reason: str | None
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    # The assistant content exactly as returned, appended back unchanged on the next request.
    raw_content: Any = None


class Llm(Protocol):
    def create(self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LlmReply: ...


ApiFactory = Callable[[str], SisApiClient]

# Phrases that usually mean "do my graded work for me". The tutor prompt already forbids it; this adds a reminder.
_GRADED_WORK = re.compile(
    r"\b(solve|do|answer|finish|complete|write)\s+(?:\w+\s+){0,2}?(my|this|the|our)\s+(?:\w+\s+){0,3}?"
    r"(assignment|homework|hw|quiz|exam|test|midterm|final|lab|project|essay|report)s?\b"
    r"|\b(answers?|solutions?)\s+(to|for)\s+(?:\w+\s+){0,3}?(assignment|homework|quiz|exam|test|midterm|lab)s?\b",
    re.IGNORECASE | re.DOTALL,
)


def looks_like_graded_work(message: str) -> bool:
    return bool(_GRADED_WORK.search(message))


FALLBACK_ANSWER = "Sorry, I couldn't finish answering that. Please try asking in a simpler way."
REFUSAL_ANSWER = "Sorry, I can't help with that request."


def run(
    request: ChatRequest,
    token: str,
    llm: Llm,
    api_factory: ApiFactory,
    search: Searcher,
    max_rounds: int = 6,
) -> ChatResponse:
    """One chat turn. `token` is the caller's own JWT; it is only handed to `api_factory`, never logged."""
    tutor = request.mode == "tutor"
    system = tutor_prompt(request.course) if tutor else SYSTEM_PROMPT
    if tutor and looks_like_graded_work(request.message):
        system = f"{system}\n\n{GRADED_WORK_GUARD}"
    tools = [] if tutor else TOOL_DEFINITIONS

    messages: list[dict[str, Any]] = [{"role": t.role, "content": t.content} for t in request.history]
    messages.append({"role": "user", "content": request.message})

    used: list[str] = []
    with api_factory(token) as api:
        for _ in range(max_rounds):
            reply = llm.create(system, messages, tools)
            if reply.stop_reason == "refusal":
                return ChatResponse(answer=REFUSAL_ANSWER, tools_used=used)
            if reply.stop_reason != "tool_use":
                if not reply.text.strip():
                    raise LlmUnavailable("The model returned an empty answer.")
                return ChatResponse(answer=reply.text.strip(), tools_used=used)
            if tutor or not reply.tool_calls:
                raise LlmUnavailable("Unexpected tool response from the model.")

            messages.append({"role": "assistant", "content": reply.raw_content})
            results = []
            for call in reply.tool_calls:
                used.append(call.name)
                log.info("tool call %s", call.name)
                results.append(
                    {"type": "tool_result", "tool_use_id": call.id, "name": call.name, "content": run_tool(call.name, call.input, api, search)}
                )
            messages.append({"role": "user", "content": results})

    return ChatResponse(answer=FALLBACK_ANSWER, tools_used=used)
