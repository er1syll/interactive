"""WebSocket /ws/sessions/{session_id}: the live twin stream of one lab session.

1. Client connects and, within 5 s, sends ``{"type": "auth", "token": "<access JWT>"}``.
2. Server answers ``hello`` (signals, variant params, current run) or closes with
   4401 (not signed in) / 4404 (no such session or no access) / 4400 (bad first message).
3. Then: client controls (run.start, control.set, ...) and server events (frames, ...).

The student who owns the session controls it (while it is active); teachers and
admins can connect to watch.
"""

from __future__ import annotations

import asyncio
import json
import uuid

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from twinlab_engine import MODELS

from app.core.db import SessionLocal
from app.core.security import TokenError, decode_access_token
from app.labs.access import get_session_for
from app.models import LabVariant, User
from app.models.enums import ActorType, Role, SessionStatus
from app.twins.live import Actor, LiveRegistry, SessionHub, Subscriber

from .protocol import auth_message

router = APIRouter()

AUTH_TIMEOUT_S = 5.0
CLOSE_BAD_REQUEST = 4400
CLOSE_UNAUTHORIZED = 4401
CLOSE_NOT_FOUND = 4404
CLOSE_UNAVAILABLE = 4409


async def _authenticate(websocket: WebSocket) -> User | None:
    try:
        raw = await asyncio.wait_for(websocket.receive_text(), AUTH_TIMEOUT_S)
        token = auth_message.validate_python(json.loads(raw)).token
    except (TimeoutError, json.JSONDecodeError, ValidationError, KeyError):
        await websocket.close(CLOSE_BAD_REQUEST, "first message must be auth")
        return None
    try:
        claims = decode_access_token(token)
    except TokenError:
        await websocket.close(CLOSE_UNAUTHORIZED, "invalid or expired token")
        return None
    async with SessionLocal() as db:
        user = await db.get(User, claims.user_id)
    if user is None or not user.is_active:
        await websocket.close(CLOSE_UNAUTHORIZED, "account not found or disabled")
        return None
    return user


async def _pump(websocket: WebSocket, sub: Subscriber) -> None:
    """Send everything queued for this connection, in order."""
    try:
        while True:
            await websocket.send_json(await sub.queue.get())
    except (WebSocketDisconnect, RuntimeError):
        return  # socket closed


@router.websocket("/ws/sessions/{session_id}")
async def session_socket(websocket: WebSocket, session_id: uuid.UUID) -> None:
    await websocket.accept()
    user = await _authenticate(websocket)
    if user is None:
        return

    async with SessionLocal() as db:
        try:
            lab_session, ctx = await get_session_for(db, user, session_id)
        except HTTPException:
            await websocket.close(CLOSE_NOT_FOUND, "session not found")
            return
        variant = await db.get(LabVariant, lab_session.variant_id)
    model_cls = MODELS.get(ctx.twin.key)
    if model_cls is None or variant is None:
        await websocket.close(CLOSE_UNAVAILABLE, "twin not available")
        return

    registry: LiveRegistry = websocket.app.state.live
    hub = registry.hub(
        session_id,
        lambda: SessionHub(
            session_id=session_id,
            model_cls=model_cls,
            twin_model_id=ctx.twin.id,
            variant_params=variant.params,
            locked=list(ctx.lab.variant_rules.get("locked", [])),
            engine=registry.engine,
            settings=registry.settings,
            on_idle=registry.drop,
        ),
    )
    is_owner = lab_session.student_id == user.id
    sub = Subscriber(
        actor=Actor(ActorType.STUDENT if user.role is Role.STUDENT else ActorType.TEACHER, user.id),
        is_owner=is_owner,
        can_control=is_owner and lab_session.status is SessionStatus.ACTIVE,
    )
    hub.join(sub)
    sender = asyncio.create_task(_pump(websocket, sub), name=f"ws-send-{session_id}")
    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break
            text = message.get("text")
            if text is None:
                sub.send(
                    {
                        "type": "error",
                        "req": None,
                        "code": "bad_message",
                        "message": "send JSON text frames",
                    }
                )
                continue
            await hub.handle(sub, text)
    except WebSocketDisconnect:
        pass
    finally:
        sender.cancel()
        # The handler may be cancelled (server shutdown, test client): leaving must
        # still complete, or the run would never pause/stop for a closed tab.
        await asyncio.shield(registry.spawn(hub.leave(sub), name=f"ws-leave-{session_id}"))
