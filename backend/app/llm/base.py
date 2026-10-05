"""Provider-neutral types for LLM calls (docs/06_ai_modules.md §1).

``app/llm/`` is the only place that talks to an LLM provider. A *turn* is one
answer to the student: the adapter streams text, runs the tool loop (calling
back into the tutor for each tool) and ends with token usage.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

MAX_TOOL_ROUNDS = 4
"""Tool rounds per answer; the last request must answer in text."""


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["developer", "user", "assistant"]
    """``developer``: trusted server data (lab context, twin snapshot), not student text."""
    content: str


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    """JSON Schema that works in strict mode: every property required, no extras."""


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class ToolActivity:
    """A tool the model called, after the tutor ran it."""

    name: str
    arguments: dict[str, Any]
    result: dict[str, Any]


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0

    def add(self, input_tokens: int, output_tokens: int, cached_tokens: int) -> None:
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.cached_tokens += cached_tokens


@dataclass(frozen=True)
class TurnEnd:
    stop: Literal["end", "max_tokens", "refused"]
    model: str
    usage: Usage = field(default_factory=Usage)


LLMEvent = TextDelta | ToolActivity | TurnEnd
ToolRunner = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


class LLMError(Exception):
    """The provider failed (network, key, quota, model). The message is for logs."""


class LLM(Protocol):
    provider: str
    model: str

    def turn(
        self,
        *,
        instructions: str,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSpec],
        run_tool: ToolRunner,
        max_output_tokens: int,
        cache_key: str,
        user_key: str,
    ) -> AsyncIterator[LLMEvent]:
        """Stream one answer. ``cache_key`` groups requests sharing a prompt prefix;
        ``user_key`` is a hashed, anonymous id of the student (abuse monitoring)."""
        ...
