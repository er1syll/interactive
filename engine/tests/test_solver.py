import math

import numpy as np
import pytest

from twinlab_engine.base import Inputs, Params, State
from twinlab_engine.models.pendulum import Pendulum
from twinlab_engine.solver import rk4_step, simulate


def decay(t: float, x: State, u: Inputs, p: Params) -> State:
    return -x


def integrate_decay(dt: float, t_end: float = 1.0) -> float:
    x = np.array([1.0])
    for k in range(round(t_end / dt)):
        x = rk4_step(decay, k * dt, x, {}, {}, dt)
    return float(x[0])


def test_rk4_matches_exponential_decay():
    assert integrate_decay(0.01) == pytest.approx(math.exp(-1.0), rel=1e-9)


def test_rk4_is_fourth_order():
    err_coarse = abs(integrate_decay(0.1) - math.exp(-1.0))
    err_fine = abs(integrate_decay(0.05) - math.exp(-1.0))
    # Halving dt should cut the error ~2^4 = 16 times for a 4th-order method.
    assert 14 < err_coarse / err_fine < 18


def test_simulate_records_every_nth_step():
    run = simulate(Pendulum(), duration=1.0, record_every=10)
    assert len(run.t) == 101
    assert run.t[0] == 0.0
    assert run.t[-1] == pytest.approx(1.0)
    assert set(run.signals) == {s.name for s in Pendulum.signals}
    assert all(len(v) == len(run.t) for v in run.signals.values())


@pytest.mark.parametrize(("duration", "record_every"), [(0.0, 1), (1.0, 0)])
def test_simulate_rejects_bad_arguments(duration, record_every):
    with pytest.raises(ValueError):
        simulate(Pendulum(), duration=duration, record_every=record_every)
