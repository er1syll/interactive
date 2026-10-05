"""AI tutor API: one chat per lab session, answers streamed as Server-Sent Events.

POST /api/tutor/conversations                 open (or reopen) the session's chat
GET  /api/tutor/conversations/{id}            history (the student, or their teacher)
POST /api/tutor/conversations/{id}/messages   ask: text/event-stream (docs/08 §4)
PUT  /api/tutor/messages/{id}/rating          thumbs up / down, for the evaluation
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from twinlab_engine import MODELS

from app.assessment.expressions import ExpressionError, evaluate
from app.assessment.grading import DEFAULT_TOLERANCE_PCT, answer_env, tolerance
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.deps import CurrentUser, SessionDep
from app.core.ratelimit import SlidingWindowLimiter
from app.labs.access import AssignmentContext, get_session_for, not_found
from app.llm import LLM, ChatMessage, LLMError, TextDelta, ToolActivity, TurnEnd
from app.llm.embeddings import Embedder
from app.models import Document, LabSession, LabVariant, TutorConversation, TutorMessage, User
from app.models.enums import DocumentStatus, TaskType, TutorMode, TutorRole
from app.rag.search import search
from app.twins.live import LiveRegistry

from .context import lab_context, render_snapshot, twin_snapshot
from .guard import LeakGuard
from .materials import MaterialSearch, Sources, render_materials
from .prompts import instructions
from .schemas import AskIn, ConversationOut, OpenConversationIn, RatingIn, TutorMessageOut
from .tools import TutorTools, tool_specs

log = logging.getLogger("twinlab.tutor")

router = APIRouter(prefix="/api/tutor", tags=["tutor"])

tutor_limiter = SlidingWindowLimiter(get_settings().tutor_messages_per_hour, 3600)
TUTOR_OFF = "The tutor is off for this assignment"


def guard_active(ctx: AssignmentContext) -> bool:
    """Hints mode before the due date (after it, the results show the answers anyway)."""
    return (
        ctx.assignment.tutor_mode is TutorMode.HINTS and datetime.now(UTC) <= ctx.assignment.due_at
    )


def _llm(request: Request) -> LLM:
    llm: LLM = request.app.state.llm
    return llm


async def _conversation_for(
    session: AsyncSession, user: User, conversation_id: uuid.UUID
) -> tuple[TutorConversation, LabSession, AssignmentContext]:
    conversation = await session.get(TutorConversation, conversation_id)
    if conversation is None or conversation.session_id is None:
        raise not_found("Conversation not found")
    try:
        lab_session, ctx = await get_session_for(session, user, conversation.session_id)
    except HTTPException:
        raise not_found("Conversation not found") from None
    return conversation, lab_session, ctx


async def _ready_materials(session: AsyncSession, course_id: uuid.UUID) -> int:
    count = await session.scalar(
        select(func.count())
        .select_from(Document)
        .where(Document.course_id == course_id, Document.status == DocumentStatus.READY)
    )
    return count or 0


async def _conversation_out(
    session: AsyncSession,
    conversation: TutorConversation,
    mode: TutorMode,
    guard: bool,
    provider: str,
) -> ConversationOut:
    messages = await session.scalars(
        select(TutorMessage)
        .where(
            TutorMessage.conversation_id == conversation.id,
            TutorMessage.role != TutorRole.TOOL,
        )
        .order_by(TutorMessage.id)
    )
    return ConversationOut(
        id=conversation.id,
        session_id=conversation.session_id,
        tutor_mode=mode,
        provider=provider,
        guard_active=guard,
        materials=await _ready_materials(session, conversation.course_id),
        messages=[TutorMessageOut.of(m) for m in messages],
    )


@router.post(
    "/conversations",
    response_model=ConversationOut,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"description": "The session's chat already existed"}},
)
async def open_conversation(
    body: OpenConversationIn,
    request: Request,
    response: Response,
    user: CurrentUser,
    session: SessionDep,
) -> ConversationOut:
    """The tutor chat of a lab session (created on first use)."""
    lab_session, ctx = await get_session_for(session, user, body.session_id)
    if lab_session.student_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the student can ask the tutor")
    mode, guard = ctx.assignment.tutor_mode, guard_active(ctx)
    if mode is TutorMode.OFF:
        raise HTTPException(status.HTTP_403_FORBIDDEN, TUTOR_OFF)

    existing = await session.scalar(
        select(TutorConversation).where(TutorConversation.session_id == lab_session.id)
    )
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        return await _conversation_out(session, existing, mode, guard, _llm(request).provider)

    conversation = TutorConversation(
        user_id=user.id, course_id=ctx.course.id, session_id=lab_session.id
    )
    session.add(conversation)
    try:
        await session.commit()
    except IntegrityError:  # a parallel request (second tab) created it first
        await session.rollback()
        theirs = await session.scalar(
            select(TutorConversation).where(TutorConversation.session_id == body.session_id)
        )
        if theirs is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Please try again") from None
        response.status_code = status.HTTP_200_OK
        conversation = theirs
    return await _conversation_out(session, conversation, mode, guard, _llm(request).provider)


@router.get("/conversations/{conversation_id}", response_model=ConversationOut)
async def get_conversation(
    conversation_id: uuid.UUID, request: Request, user: CurrentUser, session: SessionDep
) -> ConversationOut:
    """History, for the student and for their teacher (who sees flagged answers too)."""
    conversation, _, ctx = await _conversation_for(session, user, conversation_id)
    return await _conversation_out(
        session, conversation, ctx.assignment.tutor_mode, guard_active(ctx), _llm(request).provider
    )


@router.put(
    "/messages/{message_id}/rating",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def rate_message(
    message_id: int, body: RatingIn, user: CurrentUser, session: SessionDep
) -> Response:
    message = await session.get(TutorMessage, message_id)
    conversation = (
        await session.get(TutorConversation, message.conversation_id) if message else None
    )
    if (
        message is None
        or conversation is None
        or conversation.user_id != user.id
        or message.role is not TutorRole.ASSISTANT
    ):
        raise not_found("Message not found")
    message.rating = body.rating
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@dataclass
class _Question:
    """Everything the stream needs, gathered before the request's DB session closes."""

    conversation_id: uuid.UUID
    user_message_id: int
    instructions: str
    messages: list[ChatMessage]
    snapshot: dict[str, Any]
    tools: TutorTools
    specs: list[Any]
    guard: LeakGuard | None
    cache_key: str
    user_key: str
    sources: Sources = field(default_factory=Sources)
    calls: list[dict[str, Any]] = field(default_factory=list)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_class=StreamingResponse,
    responses={
        200: {"content": {"text/event-stream": {}}, "description": "The answer, streamed"},
        403: {"description": "Not the student's chat, or the tutor is off"},
        429: {"description": "Too many questions this hour"},
    },
)
async def ask(
    conversation_id: uuid.UUID,
    body: AskIn,
    request: Request,
    user: CurrentUser,
    session: SessionDep,
) -> StreamingResponse:
    """Ask the tutor. Events: ``meta``, ``token``, ``tool``, ``citation``, ``error``, ``done``."""
    settings = get_settings()
    conversation, lab_session, ctx = await _conversation_for(session, user, conversation_id)
    if conversation.user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the student can ask the tutor")
    if ctx.assignment.tutor_mode is TutorMode.OFF:
        raise HTTPException(status.HTTP_403_FORBIDDEN, TUTOR_OFF)
    key = str(user.id)
    if tutor_limiter.blocked(key):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many questions to the tutor. Try again later.",
            headers={"Retry-After": str(tutor_limiter.retry_after(key))},
        )
    model_cls = MODELS.get(ctx.twin.key)
    variant = await session.get(LabVariant, lab_session.variant_id)
    if model_cls is None or variant is None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Twin {ctx.twin.key!r} is not available")
    tutor_limiter.hit(key)

    locked = list(ctx.lab.variant_rules.get("locked", []))
    live: LiveRegistry = request.app.state.live
    snapshot = await twin_snapshot(session, live, lab_session.id)
    current = snapshot["current_run"]
    base_params = dict(current["params"]) if current else dict(variant.params)

    history = list(
        await session.scalars(
            select(TutorMessage)
            .where(
                TutorMessage.conversation_id == conversation.id,
                TutorMessage.role != TutorRole.TOOL,
            )
            .order_by(TutorMessage.id.desc())
            .limit(settings.tutor_history_messages)
        )
    )
    messages = [ChatMessage("developer", lab_context(ctx, model_cls, variant.params, locked))]
    messages += [
        ChatMessage("user" if m.role is TutorRole.USER else "assistant", m.content)
        for m in reversed(history)
        if m.content
    ]
    # Course materials matching the question, numbered for [n] citations.
    sources = Sources()
    embedder: Embedder = request.app.state.embedder
    materials = await _ready_materials(session, conversation.course_id)
    if materials:
        hits = await search(
            session, embedder, conversation.course_id, body.content, settings.rag_top_k
        )
        if found := sources.add(hits):
            messages += [ChatMessage("developer", render_materials(found))]
    messages += [ChatMessage("developer", render_snapshot(snapshot))]
    messages += [ChatMessage("user", body.content)]

    guard = None
    if guard_active(ctx):
        env = answer_env(model_cls, variant.params)
        expected = []
        for task in ctx.lab.tasks:
            if task.type in (TaskType.NUMERIC, TaskType.OBSERVATION) and task.answer_expr:
                try:
                    value = evaluate(task.answer_expr, env)
                except ExpressionError:
                    continue
                pct = DEFAULT_TOLERANCE_PCT if task.tolerance_pct is None else task.tolerance_pct
                expected.append((value, tolerance(value, pct)))
        guard = LeakGuard(expected, allowed=[*variant.params.values(), *base_params.values()])

    user_message = TutorMessage(
        conversation_id=conversation.id, role=TutorRole.USER, content=body.content
    )
    session.add(user_message)
    await session.commit()

    question = _Question(
        conversation_id=conversation.id,
        user_message_id=user_message.id,
        instructions=instructions(ctx.assignment.tutor_mode),
        messages=messages,
        snapshot=snapshot,
        tools=TutorTools(
            session_id=lab_session.id,
            model_cls=model_cls,
            locked=locked,
            base_params=base_params,
            search=MaterialSearch(conversation.course_id, embedder, sources) if materials else None,
        ),
        specs=tool_specs(model_cls, locked, materials=bool(materials)),
        guard=guard,
        cache_key=f"twinlab-tutor-{ctx.lab.id}",
        user_key=hashlib.sha256(f"twinlab:{user.id}".encode()).hexdigest()[:32],
        sources=sources,
    )
    return StreamingResponse(
        _answer(question, _llm(request), live),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _answer(q: _Question, llm: LLM, live: LiveRegistry) -> AsyncIterator[str]:
    yield _sse("meta", {"user_message_id": q.user_message_id, "snapshot": q.snapshot})
    sent: list[str] = []
    end: TurnEnd | None = None
    error: str | None = None
    try:
        async for event in llm.turn(
            instructions=q.instructions,
            messages=q.messages,
            tools=q.specs,
            run_tool=q.tools,
            max_output_tokens=get_settings().tutor_max_output_tokens,
            cache_key=q.cache_key,
            user_key=q.user_key,
        ):
            if isinstance(event, TextDelta):
                text = q.guard.feed(event.text) if q.guard else event.text
                if text:
                    sent.append(text)
                    yield _sse("token", {"text": text})
            elif isinstance(event, ToolActivity):
                q.calls.append(
                    {"name": event.name, "arguments": event.arguments, "result": event.result}
                )
                if event.name == "propose_parameters" and event.result.get("ok"):
                    yield _sse("tool", {"name": event.name, "input": event.result["proposal"]})
            elif isinstance(event, TurnEnd):
                end = event
        if q.guard and (tail := q.guard.flush()):
            sent.append(tail)
            yield _sse("token", {"text": tail})
    except LLMError as exc:
        log.warning("tutor answer failed: %s", exc)
        error = "llm_unavailable"
    except asyncio.CancelledError:  # the student closed the tab: keep what they saw
        live.spawn(_save(q, llm, "".join(sent), end), name=f"tutor-save-{q.conversation_id}")
        raise

    content = "".join(sent)
    for source in q.sources.cited(content):
        yield _sse("citation", source.citation())
    message_id = await _save(q, llm, content, end)
    if error:
        yield _sse("error", {"code": error, "message": "The tutor is not available right now."})
    elif end is not None and end.stop == "refused":
        yield _sse("error", {"code": "refused", "message": "The tutor can't help with that."})
    usage = end.usage if end else None
    yield _sse(
        "done",
        {
            "message_id": message_id,
            "stop": end.stop if end else "error",
            "flagged": bool(q.guard and q.guard.masked),
            "usage": {
                "input": usage.input_tokens if usage else 0,
                "cached": usage.cached_tokens if usage else 0,
                "output": usage.output_tokens if usage else 0,
            },
        },
    )


async def _save(q: _Question, llm: LLM, content: str, end: TurnEnd | None) -> int:
    """Store the answer with what the tutor saw and spent (docs/06 §2.6)."""
    async with SessionLocal() as db:
        message = TutorMessage(
            conversation_id=q.conversation_id,
            role=TutorRole.ASSISTANT,
            content=content,
            tool_calls={"calls": q.calls, "stop": end.stop if end else "error"},
            twin_snapshot=q.snapshot,
            citations=(
                {
                    "cited": [s.citation() for s in q.sources.cited(content)],
                    "retrieved": q.sources.retrieved(),
                }
                if q.sources.items
                else None
            ),
            model=end.model if end else llm.model,
            input_tokens=end.usage.input_tokens if end else None,
            output_tokens=end.usage.output_tokens if end else None,
            cached_tokens=end.usage.cached_tokens if end else None,
            flagged=bool(q.guard and q.guard.masked),
        )
        db.add(message)
        await db.commit()
        return message.id
