"""Messages a client may send over /ws/sessions/{id} (docs/08_backend_api.md §3).

The first message must be ``auth`` (the access token travels in the message,
not in the URL, so it never ends up in proxy or server access logs).
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, TypeAdapter

ParamValue = StrictFloat | StrictInt
Params = Annotated[dict[str, ParamValue], Field(max_length=20)]


class _Message(BaseModel):
    model_config = ConfigDict(extra="forbid")

    req: str | None = Field(default=None, max_length=64)
    """Optional request id, echoed in the ``ack`` or ``error`` reply."""


class AuthMessage(_Message):
    type: Literal["auth"]
    token: str = Field(max_length=4096)


Via = Literal["tutor"] | None
"""Set when the student applies a value the AI tutor proposed (logged with the action)."""


class StartMessage(_Message):
    type: Literal["run.start"]
    params: Params = Field(default_factory=dict)
    """Changes to the variant's values for this run (locked parameters can't change)."""
    via: Via = None


class ResetMessage(_Message):
    type: Literal["run.reset"]
    params: Params = Field(default_factory=dict)
    via: Via = None


class ControlMessage(_Message):
    type: Literal["control.set"]
    params: Params = Field(min_length=1)
    via: Via = None


class PauseMessage(_Message):
    type: Literal["run.pause"]


class ResumeMessage(_Message):
    type: Literal["run.resume"]


class StopMessage(_Message):
    type: Literal["run.stop"]


class PingMessage(_Message):
    type: Literal["ping"]


ClientMessage = Annotated[
    StartMessage
    | ResetMessage
    | ControlMessage
    | PauseMessage
    | ResumeMessage
    | StopMessage
    | PingMessage,
    Field(discriminator="type"),
]
client_message: TypeAdapter[ClientMessage] = TypeAdapter(ClientMessage)
auth_message: TypeAdapter[AuthMessage] = TypeAdapter(AuthMessage)
