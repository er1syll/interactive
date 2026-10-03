"""Types every digital twin implements (docs/03_architecture.md §5.1).

The engine, the API, the recorder and the frontend only see this interface, so a
new twin is one subclass of TwinModel plus a 3D scene on the frontend.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

import numpy as np
import numpy.typing as npt

State = npt.NDArray[np.float64]
Params = Mapping[str, float]
"""Parameter values keyed by the names in ``param_schema``, in schema units."""
Inputs = Mapping[str, float]
"""Live inputs (setpoint, load torque, heater duty …). Empty for the pendulum."""


@dataclass(frozen=True)
class SignalSpec:
    """One output signal the twin streams and records."""

    name: str
    unit: str
    label: str


@dataclass(frozen=True)
class RunData:
    """Recorded run: time axis plus one array per signal, all the same length."""

    t: npt.NDArray[np.float64]
    signals: dict[str, npt.NDArray[np.float64]]


AnswerValue = float | Callable[..., float]
"""Values exposed to lab-task expressions: numbers or helpers like ``T_exact_at(90)``."""


class TwinModel(ABC):
    """Base class for a digital-twin model.

    ``param_schema`` is a small JSON Schema object. Every property has
    ``type: number`` and a ``default``, plus either ``minimum``/``maximum`` or an
    ``enum``. Extra keys: ``x-live`` (params that may change while running) and
    ``x-group`` (UI sections).
    """

    key: ClassVar[str]
    version: ClassVar[str]
    name: ClassVar[str]
    domain: ClassVar[str]
    """Course area: physics, control, thermal, electrical."""
    supports_hardware: ClassVar[bool] = False
    param_schema: ClassVar[dict[str, Any]]
    signals: ClassVar[tuple[SignalSpec, ...]]
    inputs: ClassVar[tuple[SignalSpec, ...]] = ()
    dt: ClassVar[float]
    """Physics step in seconds."""

    # --- parameters ---------------------------------------------------------

    @classmethod
    def default_params(cls) -> dict[str, float]:
        props = cls.param_schema["properties"]
        return {name: float(spec["default"]) for name, spec in props.items()}

    @classmethod
    def live_params(cls) -> frozenset[str]:
        return frozenset(cls.param_schema.get("x-live", ()))

    @classmethod
    def validate_params(cls, params: Params | None = None) -> dict[str, float]:
        """Merge ``params`` over the defaults and check them against the schema.

        Raises ValueError on unknown names, values outside the range, or values
        not in the enum.
        """
        props = cls.param_schema["properties"]
        merged = cls.default_params()
        for name, value in (params or {}).items():
            if name not in props:
                raise ValueError(f"unknown parameter {name!r} for twin {cls.key!r}")
            merged[name] = float(value)

        for name, value in merged.items():
            spec = props[name]
            if not np.isfinite(value):
                raise ValueError(f"{name} must be a finite number")
            if "enum" in spec:
                if not any(np.isclose(value, allowed) for allowed in spec["enum"]):
                    raise ValueError(f"{name}={value} is not one of {spec['enum']}")
                continue
            low, high = spec.get("minimum", -np.inf), spec.get("maximum", np.inf)
            if not low <= value <= high:
                raise ValueError(f"{name}={value} is outside [{low}, {high}]")
        return merged

    # --- dynamics -----------------------------------------------------------

    @abstractmethod
    def initial_state(self, p: Params) -> State:
        """State vector at t = 0."""

    @abstractmethod
    def derivatives(self, t: float, x: State, u: Inputs, p: Params) -> State:
        """dx/dt of the model's ODE."""

    @abstractmethod
    def outputs(self, t: float, x: State, u: Inputs, p: Params) -> dict[str, float]:
        """Values of every signal in ``signals`` for the given state."""

    # --- analysis -----------------------------------------------------------

    def metrics(self, run: RunData, p: Params) -> dict[str, float | None]:
        """Summary numbers of a finished run. None when the run is too short."""
        return {}

    def answers_env(self, p: Params) -> dict[str, AnswerValue]:
        """Names usable in lab-task ``answer_expr``. Always includes the params."""
        return dict(p)
