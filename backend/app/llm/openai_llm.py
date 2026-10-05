"""OpenAI (Responses API) behind the LLM interface.

One answer = one or more streamed requests: text deltas go straight out; if the
model calls tools, they run and their results go back in a follow-up request
chained with ``previous_response_id`` (which also keeps reasoning between rounds).
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator, Sequence
from typing import Any

import openai
from openai import AsyncOpenAI

from .base import (
    MAX_TOOL_ROUNDS,
    ChatMessage,
    LLMError,
    LLMEvent,
    TextDelta,
    ToolActivity,
    ToolRunner,
    ToolSpec,
    TurnEnd,
    Usage,
)

log = logging.getLogger("twinlab.llm")


class OpenAILLM:
    provider = "openai"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        reasoning_effort: str = "",
        client: AsyncOpenAI | None = None,
    ) -> None:
        self.model = model
        self._reasoning_effort = reasoning_effort
        self._client = client or AsyncOpenAI(api_key=api_key, timeout=60, max_retries=1)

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
        tool_params = [
            {
                "type": "function",
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
                "strict": True,
            }
            for tool in tools
        ]
        items: list[dict[str, Any]] = [{"role": m.role, "content": m.content} for m in messages]
        previous_id: str | None = None
        usage = Usage()

        for round_no in range(MAX_TOOL_ROUNDS + 1):
            request: dict[str, Any] = {
                "model": self.model,
                "instructions": instructions,
                "input": items,
                "tools": tool_params,
                "max_output_tokens": max_output_tokens,
                "prompt_cache_key": cache_key,
                "safety_identifier": user_key,
                "stream": True,
            }
            if previous_id:
                request["previous_response_id"] = previous_id
            if self._reasoning_effort:
                request["reasoning"] = {"effort": self._reasoning_effort}
            if round_no == MAX_TOOL_ROUNDS:
                request["tool_choice"] = "none"  # enough tools: answer now

            response = None
            refused = False
            try:
                stream = await self._client.responses.create(**request)
                async for event in stream:
                    if event.type == "response.output_text.delta":
                        yield TextDelta(event.delta)
                    elif event.type == "response.refusal.delta":
                        refused = True
                    elif event.type in ("response.completed", "response.incomplete"):
                        response = event.response
                    elif event.type == "response.failed":
                        error = event.response.error
                        raise LLMError(error.message if error else "response failed")
                    elif event.type == "error":
                        raise LLMError(f"{event.code}: {event.message}")
            except openai.OpenAIError as exc:
                raise LLMError(f"{type(exc).__name__}: {exc}") from exc
            if response is None:
                raise LLMError("the stream ended without a response")

            if response.usage is not None:
                details = response.usage.input_tokens_details
                usage.add(
                    response.usage.input_tokens,
                    response.usage.output_tokens,
                    details.cached_tokens if details else 0,
                )
            if refused:
                yield TurnEnd("refused", response.model, usage)
                return

            calls = [item for item in response.output if item.type == "function_call"]
            if not calls:
                incomplete = response.status == "incomplete"
                yield TurnEnd("max_tokens" if incomplete else "end", response.model, usage)
                return

            outputs: list[dict[str, Any]] = []
            for call in calls:
                try:
                    arguments = json.loads(call.arguments)
                    result = await run_tool(call.name, arguments)
                except json.JSONDecodeError:
                    arguments, result = {}, {"ok": False, "error": "arguments are not valid JSON"}
                yield ToolActivity(call.name, arguments, result)
                outputs.append(
                    {
                        "type": "function_call_output",
                        "call_id": call.call_id,
                        "output": json.dumps(result, ensure_ascii=False),
                    }
                )
            previous_id = response.id
            items = outputs
        raise LLMError("tool loop did not finish")  # unreachable: the last round has no tools
