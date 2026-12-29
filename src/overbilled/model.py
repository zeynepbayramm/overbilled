"""The language model behind the agent. Tests replace it with a scripted one."""

import json
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from overbilled.config import Settings

Message = dict[str, Any]
_RETRY_PAUSE_SECONDS = 2.0


class ModelError(RuntimeError):
    """The model could not be reached or gave no usable reply."""


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON as the model wrote it, which may be broken


@dataclass(frozen=True)
class Reply:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0


class Model(Protocol):
    name: str

    def reply(self, messages: list[Message], tools: list[dict[str, Any]]) -> Reply: ...


class LiteLLMModel:
    def __init__(self, settings: Settings) -> None:
        self.name = settings.model
        self._settings = settings
        self._local = settings.model.startswith("ollama_chat/")

    def reply(self, messages: list[Message], tools: list[dict[str, Any]]) -> Reply:
        self._check_length(messages, tools)
        import litellm  # slow to load, and tests rarely need it

        litellm.suppress_debug_info = True
        arguments = self._arguments(messages, tools)
        try:
            try:
                raw = litellm.completion(**arguments)
            except (litellm.InternalServerError, litellm.ServiceUnavailableError):
                # Ollama restarts a crashed model server on the next request.
                time.sleep(_RETRY_PAUSE_SECONDS)
                raw = litellm.completion(**arguments)
        except Exception as error:  # LiteLLM raises many provider-specific types
            raise ModelError(f"{self.name}: {error}") from error
        message = raw.choices[0].message
        usage = getattr(raw, "usage", None)
        return Reply(
            text=message.content or "",
            tool_calls=[
                ToolCall(call.id, call.function.name or "", call.function.arguments or "{}")
                for call in message.tool_calls or []
            ],
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
        )

    def _check_length(self, messages: list[Message], tools: list[dict[str, Any]]) -> None:
        """Ollama silently drops the start of a conversation that is too long, so refuse it."""
        if not self._local:
            return
        limit = 3 * (self._settings.context_tokens - self._settings.max_output_tokens)
        length = len(json.dumps([messages, tools], ensure_ascii=False))
        if length > limit:
            raise ModelError(
                f"The audit no longer fits into the context ({length} characters, limit about "
                f"{limit}). Raise OVERBILLED_CONTEXT_TOKENS."
            )

    def _arguments(self, messages: list[Message], tools: list[dict[str, Any]]) -> dict[str, Any]:
        arguments: dict[str, Any] = {
            "model": self.name,
            "messages": messages,
            "tools": tools,
            "temperature": 0,
            "max_tokens": self._settings.max_output_tokens,
            "timeout": self._settings.timeout_seconds,
        }
        if self._local:
            arguments["api_base"] = self._settings.ollama_base_url
            arguments["num_ctx"] = self._settings.context_tokens
            arguments["reasoning_effort"] = self._settings.reasoning
        elif self._settings.reasoning != "none":
            arguments["reasoning_effort"] = self._settings.reasoning
        return arguments
