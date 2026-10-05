import json
import math

import httpx2
import pytest
from openai import AsyncOpenAI

from app.llm import LLMError
from app.llm.embeddings import BATCH, DIMS, HashEmbedder, OpenAIEmbedder


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


async def test_hash_vectors_are_normalised_and_lexical():
    embedder = HashEmbedder()
    period, periods, damping = await embedder.embed(
        ["Период маятника зависит от длины нити", "периоды маятников и длина", "затухание и трение"]
    )
    assert len(period) == DIMS
    assert math.isclose(sum(v * v for v in period), 1.0, rel_tol=1e-9)
    # Shared words and word parts (character trigrams) bring texts closer.
    assert cosine(period, periods) > cosine(period, damping)
    assert (await embedder.embed([""]))[0] == [0.0] * DIMS


def openai_embedder(requests, status=200):
    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        requests.append(body)
        if status != 200:
            return httpx2.Response(status, json={"error": {"message": "quota", "type": "x"}})
        data = [
            {"object": "embedding", "index": i, "embedding": [float(i + 1)] * 4}
            for i in range(len(body["input"]))
        ]
        data.reverse()  # the API may return them in any order
        return httpx2.Response(
            200,
            json={
                "object": "list",
                "data": data,
                "model": body["model"],
                "usage": {"prompt_tokens": 3, "total_tokens": 3},
            },
        )

    client = AsyncOpenAI(
        api_key="test",
        base_url="http://openai.test/v1",
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    return OpenAIEmbedder(api_key="test", model="text-embedding-3-small", client=client)


async def test_openai_embeddings_are_batched_ordered_and_shortened():
    requests: list[dict] = []
    texts = [f"text {i}" for i in range(BATCH + 3)]

    vectors = await openai_embedder(requests).embed(texts)

    assert [len(r["input"]) for r in requests] == [BATCH, 3]
    assert all(r["dimensions"] == DIMS and r["model"] == "text-embedding-3-small" for r in requests)
    assert len(vectors) == len(texts)
    # In input order (index 0 first) and normalised.
    assert vectors[0] == pytest.approx([0.5] * 4)
    assert all(math.isclose(sum(v * v for v in vec), 1.0) for vec in vectors)


async def test_openai_failure_is_an_llm_error():
    with pytest.raises(LLMError, match="RateLimitError"):
        await openai_embedder([], status=429).embed(["x"])
