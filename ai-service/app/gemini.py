"""Gemini Developer API adapter for the SIS tool loop and career explanations."""

import logging
import random
import time
from typing import Any

import httpx
import httpx2
from google import genai
from google.genai import errors, types

from app.chat.agent import FreeQuotaUnavailable, LlmNotConfigured, LlmReply, LlmUnavailable, ToolCall
from app.config import GEMINI_MODEL, Settings

log = logging.getLogger(__name__)


def _contents(messages: list[dict[str, Any]]) -> list[types.Content]:
    turns = []
    for message in messages:
        content = message["content"]
        if isinstance(content, types.Content):
            # Replay the original model turn, including function IDs and opaque thought signatures.
            turns.append(content)
        elif isinstance(content, str):
            role = "model" if message["role"] == "assistant" else "user"
            turns.append(types.Content(role=role, parts=[types.Part.from_text(text=content)]))
        else:
            parts = [
                types.Part(function_response=types.FunctionResponse(
                    id=result["tool_use_id"], name=result["name"], response={"output": result["content"]},
                ))
                for result in content
            ]
            turns.append(types.Content(role="user", parts=parts))
    return turns


class GeminiLlm:
    def __init__(self, settings: Settings, *, retry_unavailable: bool = False) -> None:
        if not settings.gemini_api_key.get_secret_value().strip() or not settings.gemini_free_tier_confirmed:
            raise LlmNotConfigured("Set a Gemini key and confirm the project's free quota.")
        self._settings = settings
        # One instance per incoming message, shared by all of its tool rounds.
        self._retries_left = 2 if retry_unavailable else 0

    def create(self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LlmReply:
        declarations = [
            types.FunctionDeclaration(name=t["name"], description=t["description"], parameters_json_schema=t["input_schema"])
            for t in tools
        ]
        config = types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=self._settings.llm_max_tokens,
            tools=[types.Tool(function_declarations=declarations)] if tools else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            automatic_continuation=False,
        )
        try:
            with genai.Client(
                enterprise=False,
                api_key=self._settings.gemini_api_key.get_secret_value().strip(),
                http_options=types.HttpOptions(
                    base_url="https://generativelanguage.googleapis.com",
                    timeout=15_000, retry_options=types.HttpRetryOptions(attempts=1),
                ),
            ) as client:
                contents = _contents(messages)
                while True:
                    try:
                        response = client.models.generate_content(model=GEMINI_MODEL, contents=contents, config=config)
                        break
                    except errors.APIError as ex:
                        if ex.code != 503 or self._retries_left == 0:
                            raise
                        delay = 2 ** (2 - self._retries_left) + random.uniform(0, 0.5)
                        self._retries_left -= 1
                        log.warning("Gemini returned HTTP 503. Retrying in %.2f seconds.", delay)
                        time.sleep(delay)
        except errors.APIError as ex:
            if ex.code == 429:
                raise FreeQuotaUnavailable("Gemini quota unavailable.") from None
            if ex.code in (401, 403):
                raise LlmNotConfigured("Gemini access was refused.") from None
            raise LlmUnavailable("Gemini request failed.") from None
        except (httpx.TransportError, httpx2.TransportError, ValueError, TimeoutError):
            raise LlmUnavailable("Gemini did not return a usable response.") from None

        if response.prompt_feedback and response.prompt_feedback.block_reason:
            return LlmReply("refusal", "")
        if not response.candidates:
            raise LlmUnavailable("Gemini returned no candidates.")
        candidate = response.candidates[0]
        if candidate.finish_reason in {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"}:
            return LlmReply("refusal", "")
        if candidate.finish_reason != "STOP" or not candidate.content or not candidate.content.parts:
            raise LlmUnavailable("Gemini returned an incomplete answer.")
        calls = []
        text = []
        for part in candidate.content.parts:
            if part.function_call:
                call = part.function_call
                if not call.name or not any(t["name"] == call.name for t in tools):
                    raise LlmUnavailable("Unexpected function call.")
                calls.append(ToolCall(call.id, call.name, call.args or {}))
            elif part.text and not part.thought:
                text.append(part.text)
        answer = "".join(text).strip()
        if not calls and not answer:
            raise LlmUnavailable("Gemini returned an empty answer.")
        return LlmReply("tool_use" if calls else "end_turn", answer, calls, candidate.content)
