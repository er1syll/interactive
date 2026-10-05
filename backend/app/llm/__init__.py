"""LLM adapter: the only place that talks to an LLM provider (docs/06_ai_modules.md §1)."""

from __future__ import annotations

from app.core.config import Settings

from .base import (
    LLM,
    ChatMessage,
    LLMError,
    LLMEvent,
    TextDelta,
    ToolActivity,
    ToolSpec,
    TurnEnd,
    Usage,
)

__all__ = [
    "LLM",
    "ChatMessage",
    "LLMError",
    "LLMEvent",
    "TextDelta",
    "ToolActivity",
    "ToolSpec",
    "TurnEnd",
    "Usage",
    "build_llm",
]


def build_llm(settings: Settings) -> LLM:
    """OpenAI if configured (or forced), else the offline demo model."""
    if settings.llm_backend == "openai":
        from .openai_llm import OpenAILLM

        return OpenAILLM(
            api_key=settings.openai_api_key,
            model=settings.openai_model,
            reasoning_effort=settings.openai_reasoning_effort,
        )
    from .fake import FakeLLM

    return FakeLLM(delay=0.02)
