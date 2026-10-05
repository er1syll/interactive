"""Hybrid retrieval: vector + full-text, fused with Reciprocal Rank Fusion (docs/06 §3.2).

The keyword side ORs the question's words with a crude prefix match ("периода" →
"период:*"), since the 'simple' text-search config has no Russian stemmer. The
vector side only compares chunks embedded with the same model as the question.
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.llm import LLMError
from app.llm.embeddings import Embedder

log = logging.getLogger("twinlab.rag")

CANDIDATES = 20
RRF_K = 60
MAX_TERMS = 16
WORD = re.compile(r"\w{3,}", re.UNICODE)


@dataclass(frozen=True)
class Hit:
    chunk_id: int
    document_id: uuid.UUID
    title: str
    page: int | None
    heading: str | None
    content: str
    score: float


def keyword_query(question: str) -> str:
    """``to_tsquery`` text: the question's words ORed, long ones as prefixes."""
    terms: list[str] = []
    for word in WORD.findall(question.lower()):
        term = f"{word[:6]}:*" if len(word) > 6 else word
        if term not in terms:
            terms.append(term)
    return " | ".join(terms[:MAX_TERMS])


async def search(
    db: AsyncSession, embedder: Embedder, course_id: uuid.UUID, question: str, k: int
) -> list[Hit]:
    vector: list[float] | None
    try:
        vector = (await embedder.embed([question]))[0]
    except LLMError as exc:  # the keyword half still works
        log.warning("query embedding failed: %s", exc)
        vector = None
    terms = keyword_query(question)

    parts: list[str] = []
    params: dict[str, object] = {"course_id": course_id, "k": k}
    ready = "d.course_id = :course_id AND d.status = 'ready'"
    if vector is not None:
        params["qvec"] = "[" + ",".join(f"{v:.6f}" for v in vector) + "]"
        params["model"] = embedder.model
        parts.append(
            f"""SELECT c.id, row_number() OVER (ORDER BY c.embedding <=> CAST(:qvec AS vector)) AS r
            FROM document_chunks c JOIN documents d ON d.id = c.document_id
            WHERE {ready} AND d.embedding_model = :model
            ORDER BY c.embedding <=> CAST(:qvec AS vector) LIMIT {CANDIDATES}"""
        )
    if terms:
        params["terms"] = terms
        parts.append(
            f"""SELECT c.id, row_number() OVER (ORDER BY ts_rank_cd(c.tsv, q) DESC) AS r
            FROM document_chunks c JOIN documents d ON d.id = c.document_id,
                 to_tsquery('simple', :terms) q
            WHERE {ready} AND c.tsv @@ q
            ORDER BY ts_rank_cd(c.tsv, q) DESC LIMIT {CANDIDATES}"""
        )
    if not parts:
        return []
    union = " UNION ALL ".join(f"({part})" for part in parts)
    rows = await db.execute(
        text(
            f"""WITH fused AS (
                SELECT id, SUM(1.0 / ({RRF_K} + r)) AS score FROM ({union}) u GROUP BY id
            )
            SELECT c.id, c.document_id, d.title, c.page, c.heading, c.content, f.score
            FROM fused f
            JOIN document_chunks c ON c.id = f.id
            JOIN documents d ON d.id = c.document_id
            ORDER BY f.score DESC, c.id
            LIMIT :k"""
        ),
        params,
    )
    # SUM() of numerics comes back as Decimal: make the score a plain float (JSON, logs).
    return [
        Hit(
            chunk_id=chunk_id,
            document_id=document_id,
            title=title,
            page=page,
            heading=heading,
            content=content,
            score=float(score),
        )
        for chunk_id, document_id, title, page, heading, content, score in rows
    ]
