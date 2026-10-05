"""The OpenAI adapter against a fake HTTP server: real SDK parsing, no network, no cost."""

import json

import httpx2
import pytest
from openai import AsyncOpenAI

from app.llm import ChatMessage, LLMError, TextDelta, ToolActivity, ToolSpec, TurnEnd
from app.llm.openai_llm import OpenAILLM

TOOL = ToolSpec(
    "propose_parameters",
    "Suggest values.",
    {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
)


def sse(*events: dict) -> bytes:
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


def delta(text: str, n: int) -> dict:
    return {
        "type": "response.output_text.delta",
        "delta": text,
        "item_id": "msg_1",
        "output_index": 0,
        "content_index": 0,
        "logprobs": [],
        "sequence_number": n,
    }


def finished(response_id: str, output: list, status="completed", tokens=(100, 20, 80)) -> dict:
    kind = "response.completed" if status == "completed" else "response.incomplete"
    return {
        "type": kind,
        "sequence_number": 99,
        "response": {
            "id": response_id,
            "object": "response",
            "created_at": 0,
            "model": "gpt-5-mini-2026",
            "status": status,
            "output": output,
            "parallel_tool_calls": True,
            "tool_choice": "auto",
            "tools": [],
            "usage": {
                "input_tokens": tokens[0],
                "input_tokens_details": {"cached_tokens": tokens[2], "cache_write_tokens": 0},
                "output_tokens": tokens[1],
                "output_tokens_details": {"reasoning_tokens": 5},
                "total_tokens": tokens[0] + tokens[1],
            },
        },
    }


def function_call(arguments: str) -> dict:
    return {
        "type": "function_call",
        "id": "fc_1",
        "call_id": "call_1",
        "name": "propose_parameters",
        "arguments": arguments,
        "status": "completed",
    }


def make_llm(responses: list[bytes], requests: list[dict], status_code=200) -> OpenAILLM:
    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(json.loads(request.content))
        body = responses.pop(0)
        return httpx2.Response(
            status_code, content=body, headers={"content-type": "text/event-stream"}
        )

    client = AsyncOpenAI(
        api_key="test-key",
        base_url="http://openai.test/v1",
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    return OpenAILLM(api_key="test-key", model="gpt-5-mini", reasoning_effort="low", client=client)


async def collect(llm: OpenAILLM, run_tool=None):
    async def default_tool(name, arguments):
        return {"ok": True, "echo": arguments}

    return [
        event
        async for event in llm.turn(
            instructions="Be a tutor.",
            messages=[ChatMessage("developer", "<lab_context/>"), ChatMessage("user", "Why?")],
            tools=[TOOL],
            run_tool=run_tool or default_tool,
            max_output_tokens=500,
            cache_key="lab-1",
            user_key="anon-1",
        )
    ]


async def test_streams_text_runs_tools_and_chains_the_follow_up():
    requests: list[dict] = []
    call = function_call('{"x": 1}')
    llm = make_llm(
        [
            sse(delta("Try ", 1), delta("this.", 2), finished("resp_1", [call])),
            sse(delta(" Watch the peaks.", 1), finished("resp_2", [], tokens=(150, 30, 120))),
        ],
        requests,
    )

    events = await collect(llm)

    texts = [e.text for e in events if isinstance(e, TextDelta)]
    assert texts == ["Try ", "this.", " Watch the peaks."]
    activity = next(e for e in events if isinstance(e, ToolActivity))
    assert activity.name == "propose_parameters"
    assert activity.arguments == {"x": 1}
    assert activity.result == {"ok": True, "echo": {"x": 1}}
    end = events[-1]
    assert isinstance(end, TurnEnd)
    assert end.stop == "end" and end.model == "gpt-5-mini-2026"
    assert (end.usage.input_tokens, end.usage.output_tokens, end.usage.cached_tokens) == (
        250,
        50,
        200,
    )

    first, second = requests
    assert first["model"] == "gpt-5-mini" and first["stream"] is True
    assert first["instructions"] == "Be a tutor."
    assert first["input"][0] == {"role": "developer", "content": "<lab_context/>"}
    assert first["tools"][0]["strict"] is True and first["tools"][0]["type"] == "function"
    assert first["reasoning"] == {"effort": "low"}
    assert first["prompt_cache_key"] == "lab-1" and first["safety_identifier"] == "anon-1"
    assert "previous_response_id" not in first
    # The follow-up carries only the tool result, chained to the first response.
    assert second["previous_response_id"] == "resp_1"
    assert second["input"] == [
        {
            "type": "function_call_output",
            "call_id": "call_1",
            "output": json.dumps({"ok": True, "echo": {"x": 1}}),
        }
    ]
    assert second["instructions"] == "Be a tutor."


async def test_bad_tool_arguments_go_back_as_an_error():
    requests: list[dict] = []
    llm = make_llm(
        [
            sse(finished("resp_1", [function_call("{not json")])),
            sse(delta("Sorry.", 1), finished("resp_2", [])),
        ],
        requests,
    )
    events = await collect(llm)
    activity = next(e for e in events if isinstance(e, ToolActivity))
    assert activity.result["ok"] is False
    assert "not valid JSON" in json.loads(requests[1]["input"][0]["output"])["error"]


async def test_cut_off_answer_reports_max_tokens():
    llm = make_llm([sse(delta("Long", 1), finished("resp_1", [], status="incomplete"))], [])
    assert (await collect(llm))[-1].stop == "max_tokens"


async def test_refusal_ends_the_turn():
    refusal = {
        "type": "response.refusal.delta",
        "delta": "I can't",
        "item_id": "msg_1",
        "output_index": 0,
        "content_index": 0,
        "sequence_number": 1,
    }
    llm = make_llm([sse(refusal, finished("resp_1", []))], [])
    events = await collect(llm)
    assert not [e for e in events if isinstance(e, TextDelta)]
    assert events[-1].stop == "refused"


async def test_api_errors_become_llm_errors():
    llm = make_llm([b'{"error": {"message": "Incorrect API key", "type": "invalid"}}'], [], 401)
    with pytest.raises(LLMError, match="AuthenticationError"):
        await collect(llm)


async def test_stream_error_event_becomes_llm_error():
    error = {"type": "error", "code": "server_error", "message": "boom", "sequence_number": 1}
    llm = make_llm([sse(error)], [])
    with pytest.raises(LLMError, match="boom"):
        await collect(llm)
