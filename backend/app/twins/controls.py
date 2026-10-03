"""Checks for parameter changes coming from the workspace.

Before a run (start/reset) a student may change any parameter that the variant
doesn't lock. During a run only "live" parameters (``x-live`` in the schema,
e.g. damping) may change. Values must stay inside the schema's limits.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping

from twinlab_engine import TwinModel


class ControlError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _numbers(raw: Mapping[str, object]) -> dict[str, float]:
    out: dict[str, float] = {}
    for name, value in raw.items():
        if (
            isinstance(value, bool)
            or not isinstance(value, int | float)
            or not math.isfinite(value)
        ):
            raise ControlError("param_invalid", f"{name} must be a number")
        out[name] = float(value)
    return out


def _check_names(
    model_cls: type[TwinModel], names: Collection[str], locked: Collection[str]
) -> None:
    props = model_cls.param_schema["properties"]
    for name in names:
        if name not in props:
            raise ControlError("param_unknown", f"unknown parameter {name!r}")
        if name in locked:
            raise ControlError("param_locked", f"{name} is fixed by your variant")


def _validated(model_cls: type[TwinModel], params: dict[str, float]) -> dict[str, float]:
    try:
        return model_cls.validate_params(params)
    except ValueError as exc:
        raise ControlError("param_invalid", str(exc)) from None


def start_params(
    model_cls: type[TwinModel],
    base: Mapping[str, float],
    locked: Collection[str],
    overrides: Mapping[str, object],
) -> dict[str, float]:
    """Full parameter set for a new run: ``base`` plus the student's changes."""
    changes = _numbers(overrides)
    _check_names(model_cls, changes, locked)
    return _validated(model_cls, {**base, **changes})


def live_changes(
    model_cls: type[TwinModel],
    current: Mapping[str, float],
    locked: Collection[str],
    updates: Mapping[str, object],
) -> dict[str, float]:
    """Validated changes that may be applied while the run is going."""
    changes = _numbers(updates)
    if not changes:
        raise ControlError("param_invalid", "no parameters given")
    _check_names(model_cls, changes, locked)
    live = model_cls.live_params()
    for name in changes:
        if name not in live:
            raise ControlError(
                "param_not_live", f"{name} can only be changed before a run (use reset)"
            )
    validated = _validated(model_cls, {**current, **changes})
    return {name: validated[name] for name in changes}
