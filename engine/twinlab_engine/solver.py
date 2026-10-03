"""Fixed-step RK4 integration and offline simulation.

The real-time engine (Step 5) calls ``rk4_step`` in its own paced loop.
``simulate`` runs a whole experiment at once for tests, notebooks and for
computing reference answers.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from .base import Inputs, Params, RunData, State, TwinModel

Derivatives = Callable[[float, State, Inputs, Params], State]

_NO_INPUTS: Inputs = {}


def rk4_step(f: Derivatives, t: float, x: State, u: Inputs, p: Params, dt: float) -> State:
    """Advance ``x`` by one classic 4th-order Runge–Kutta step."""
    k1 = f(t, x, u, p)
    k2 = f(t + dt / 2, x + dt / 2 * k1, u, p)
    k3 = f(t + dt / 2, x + dt / 2 * k2, u, p)
    k4 = f(t + dt, x + dt * k3, u, p)
    return x + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)


def simulate(
    model: TwinModel,
    params: Params | None = None,
    duration: float = 10.0,
    dt: float | None = None,
    record_every: int = 1,
) -> RunData:
    """Run ``model`` from t = 0 to ``duration`` seconds with no live inputs.

    Every ``record_every``-th step is recorded, including t = 0.
    """
    if duration <= 0:
        raise ValueError("duration must be positive")
    if record_every < 1:
        raise ValueError("record_every must be >= 1")

    p = model.validate_params(params)
    step = dt if dt is not None else model.dt
    n_steps = round(duration / step)
    n_samples = n_steps // record_every + 1

    t_rec = np.empty(n_samples)
    rec = {s.name: np.empty(n_samples) for s in model.signals}

    def record(i: int, t: float, x: State) -> None:
        t_rec[i] = t
        for name, value in model.outputs(t, x, _NO_INPUTS, p).items():
            rec[name][i] = value

    x = model.initial_state(p)
    record(0, 0.0, x)
    sample = 1
    for k in range(1, n_steps + 1):
        x = rk4_step(model.derivatives, (k - 1) * step, x, _NO_INPUTS, p, step)
        if k % record_every == 0:
            record(sample, k * step, x)
            sample += 1

    return RunData(t=t_rec, signals=rec)
