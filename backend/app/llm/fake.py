"""Offline stand-in for the LLM: used by tests, E2E runs and when no API key is set.

Tests give it a script (what to say and which tools to call, round by round).
Without a script it gives a short demo answer, so the whole tutor flow works
on a laptop with no key and no cost.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any

from .base import (
    MAX_TOOL_ROUNDS,
    ChatMessage,
    LLMEvent,
    TextDelta,
    ToolActivity,
    ToolRunner,
    ToolSpec,
    TurnEnd,
    Usage,
)

SUGGEST = re.compile(r"предлож|попроб|опыт|suggest|try|experiment", re.IGNORECASE)


@dataclass(frozen=True)
class FakeRound:
    text: str = ""
    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)


class FakeLLM:
    provider = "fake"
    model = "fake-tutor"

    def __init__(self, script: list[list[FakeRound]] | None = None, delay: float = 0.0) -> None:
        """``script``: one list of rounds per answer, used in order."""
        self.script = list(script or [])
        self.delay = delay
        self.requests: list[dict[str, Any]] = []
        """What each answer was asked with (for tests)."""

    async def turn(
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
        self.requests.append(
            {"instructions": instructions, "messages": list(messages), "tools": list(tools)}
        )
        rounds = self.script.pop(0) if self.script else self._demo(messages, tools)
        for round_ in rounds[: MAX_TOOL_ROUNDS + 1]:
            for word in re.findall(r"\S+\s*|\s+", round_.text):
                if self.delay:
                    await asyncio.sleep(self.delay)
                yield TextDelta(word)
            for name, arguments in round_.calls:
                yield ToolActivity(name, arguments, await run_tool(name, arguments))
        chars = sum(len(m.content) for m in messages) + len(instructions)
        yield TurnEnd("end", self.model, Usage(chars // 4, 60, 0))

    @staticmethod
    def _demo(messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]) -> list[FakeRound]:
        question = messages[-1].content if messages else ""
        russian = bool(re.search(r"[а-яё]", question, re.IGNORECASE))
        text = (
            "**Демо-режим:** ИИ не подключён (нет `OPENAI_API_KEY`), отвечает заглушка. "
            "Подсказка: измерьте время нескольких полных колебаний по графику $\\theta(t)$ "
            "и сравните период с формулой $T_0 = 2\\pi\\sqrt{L/g}$."
            if russian
            else "**Demo mode:** no AI is connected (no `OPENAI_API_KEY`), this is a stub. "
            "Hint: time several full swings on the $\\theta(t)$ chart and compare the period "
            "with $T_0 = 2\\pi\\sqrt{L/g}$."
        )
        if any(m.role == "developer" and "<materials>" in m.content for m in messages):
            text += (
                " Подробнее — в материалах курса [1]."
                if russian
                else (" More in the course materials [1].")
            )
        propose = next((t for t in tools if t.name == "propose_parameters"), None)
        names = (
            propose.parameters["properties"]["changes"]["items"]["properties"]["name"]["enum"]
            if propose
            else []
        )
        if SUGGEST.search(question) and "b" in names:
            reason = (
                "Посмотрите, как затухание уменьшает амплитуду и почти не меняет период."
                if russian
                else "Watch damping shrink the amplitude while the period barely changes."
            )
            proposal = {"changes": [{"name": "b", "value": 0.05}], "reason": reason}
            return [FakeRound(text, [("propose_parameters", proposal)])]
        return [FakeRound(text)]
