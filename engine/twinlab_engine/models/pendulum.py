"""T1: damped nonlinear pendulum (docs/05_digital_twins.md).

State x = [θ, ω] in rad, rad/s:

    dθ/dt = ω
    dω/dt = −(g/L)·sin θ − b/(m·L²)·ω
"""

from __future__ import annotations

import math
from typing import Any, ClassVar

import numpy as np
import numpy.typing as npt
from scipy.special import ellipk

from ..base import AnswerValue, Inputs, Params, RunData, SignalSpec, State, TwinModel


def small_angle_period(L: float, g: float) -> float:
    """T₀ = 2π·√(L/g)."""
    return 2 * math.pi * math.sqrt(L / g)


def exact_period(L: float, g: float, theta0_deg: float) -> float:
    """Exact undamped period for amplitude θ₀: T = 4·√(L/g)·K(k), k = sin(θ₀/2).

    SciPy's ``ellipk`` takes the parameter m = k², not the modulus k.
    """
    k = math.sin(math.radians(abs(theta0_deg)) / 2)
    return 4 * math.sqrt(L / g) * float(ellipk(k * k))


def upward_zero_crossings(t: npt.NDArray[np.float64], y: npt.NDArray[np.float64]) -> list[float]:
    """Times where ``y`` crosses zero going up, linearly interpolated between samples."""
    idx = np.nonzero((y[:-1] < 0) & (y[1:] >= 0))[0]
    return [float(t[i] - y[i] * (t[i + 1] - t[i]) / (y[i + 1] - y[i])) for i in idx]


def positive_peaks(y: npt.NDArray[np.float64]) -> list[float]:
    """Values of local maxima above zero, refined with a parabola through 3 samples."""
    i = np.nonzero((y[1:-1] > y[:-2]) & (y[1:-1] >= y[2:]) & (y[1:-1] > 0))[0] + 1
    y0, y1, y2 = y[i - 1], y[i], y[i + 1]
    curvature = y0 - 2 * y1 + y2
    with np.errstate(divide="ignore", invalid="ignore"):
        refined = np.where(curvature < 0, y1 - (y0 - y2) ** 2 / (8 * curvature), y1)
    return [float(v) for v in refined]


class Pendulum(TwinModel):
    key = "pendulum"
    version = "1.0"
    name = "Damped pendulum"
    domain = "physics"
    dt = 0.001

    param_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "L": {
                "type": "number",
                "title": "Length",
                "unit": "m",
                "minimum": 0.1,
                "maximum": 2.0,
                "step": 0.01,
                "default": 1.0,
            },
            "m": {
                "type": "number",
                "title": "Mass",
                "unit": "kg",
                "minimum": 0.1,
                "maximum": 5.0,
                "step": 0.1,
                "default": 1.0,
            },
            "b": {
                "type": "number",
                "title": "Damping",
                "unit": "N·m·s",
                "minimum": 0.0,
                "maximum": 0.5,
                "step": 0.005,
                "default": 0.02,
            },
            "g": {
                "type": "number",
                "title": "Gravity",
                "unit": "m/s²",
                "enum": [1.62, 3.71, 9.81, 24.79],
                "x-enum-labels": ["Moon", "Mars", "Earth", "Jupiter"],
                "default": 9.81,
            },
            "theta0": {
                "type": "number",
                "title": "Initial angle",
                "unit": "deg",
                "minimum": -170.0,
                "maximum": 170.0,
                "step": 1.0,
                "default": 10.0,
            },
        },
        "required": ["L", "m", "b", "g", "theta0"],
        "x-live": ["b"],
        "x-group": {"Geometry": ["L", "m"], "Environment": ["g", "b"], "Start": ["theta0"]},
    }

    signals = (
        SignalSpec("theta", "rad", "Angle θ"),
        SignalSpec("omega", "rad/s", "Angular velocity ω"),
        SignalSpec("Ek", "J", "Kinetic energy"),
        SignalSpec("Ep", "J", "Potential energy"),
        SignalSpec("E", "J", "Total energy"),
    )

    def initial_state(self, p: Params) -> State:
        return np.array([math.radians(p["theta0"]), 0.0])

    def derivatives(self, t: float, x: State, u: Inputs, p: Params) -> State:
        theta, omega = x
        L, m = p["L"], p["m"]
        alpha = -(p["g"] / L) * math.sin(theta) - p["b"] / (m * L * L) * omega
        return np.array([omega, alpha])

    def outputs(self, t: float, x: State, u: Inputs, p: Params) -> dict[str, float]:
        theta, omega = float(x[0]), float(x[1])
        L, m = p["L"], p["m"]
        Ek = 0.5 * m * L * L * omega * omega
        Ep = m * p["g"] * L * (1 - math.cos(theta))
        return {"theta": theta, "omega": omega, "Ek": Ek, "Ep": Ep, "E": Ek + Ep}

    def metrics(self, run: RunData, p: Params) -> dict[str, float | None]:
        theta, energy = run.signals["theta"], run.signals["E"]

        crossings = upward_zero_crossings(run.t, theta)
        period = float(np.mean(np.diff(crossings))) if len(crossings) >= 2 else None

        peaks = positive_peaks(theta)
        decay = None
        if len(peaks) >= 2:
            decay = float(np.mean(np.array(peaks[1:]) / np.array(peaks[:-1])))
        log_decrement = -math.log(decay) if decay is not None and decay > 0 else None

        e0 = float(energy[0])
        energy_loss = (e0 - float(energy[-1])) / e0 * 100 if e0 > 0 else None

        return {
            "period_s": period,
            "decay_ratio": decay,
            "log_decrement": log_decrement,
            "energy_loss_pct": energy_loss,
        }

    def answers_env(self, p: Params) -> dict[str, AnswerValue]:
        L, g, m = p["L"], p["g"], p["m"]
        T_exact = exact_period(L, g, p["theta0"])
        gamma = p["b"] / (2 * m * L * L)

        def T_exact_at(theta0_deg: float) -> float:
            return exact_period(L, g, theta0_deg)

        env: dict[str, AnswerValue] = dict(p)
        env.update(
            omega0=math.sqrt(g / L),
            T0=small_angle_period(L, g),
            T_exact=T_exact,
            T_exact_at=T_exact_at,
            gamma=gamma,
            delta=gamma * T_exact,  # log decrement, small-damping approximation
        )
        return env
