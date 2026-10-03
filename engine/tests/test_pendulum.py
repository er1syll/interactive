"""Validation of the pendulum twin against analytic results (thesis 2.5 / 4.3)."""

import math

import numpy as np
import pytest

from twinlab_engine import get_model, simulate
from twinlab_engine.models.pendulum import Pendulum, exact_period, small_angle_period

pendulum = Pendulum()


def measured(params: dict[str, float], duration: float = 20.0) -> dict[str, float | None]:
    p = pendulum.validate_params(params)
    return pendulum.metrics(simulate(pendulum, p, duration), p)


# --- schema -------------------------------------------------------------------


def test_registry_returns_pendulum():
    assert isinstance(get_model("pendulum"), Pendulum)
    with pytest.raises(KeyError):
        get_model("no_such_twin")


def test_defaults_pass_validation():
    assert Pendulum.validate_params() == Pendulum.default_params()


@pytest.mark.parametrize(
    "bad",
    [{"L": 5.0}, {"L": 0.0}, {"b": -0.1}, {"g": 5.0}, {"theta0": 180.0}, {"length": 1.0}],
)
def test_invalid_params_rejected(bad):
    with pytest.raises(ValueError):
        Pendulum.validate_params(bad)


def test_only_damping_is_live():
    assert Pendulum.live_params() == {"b"}


# --- period -------------------------------------------------------------------


@pytest.mark.parametrize(("L", "g"), [(0.5, 9.81), (1.0, 9.81), (2.0, 9.81), (1.0, 1.62)])
def test_small_angle_period_matches_formula(L, g):
    # At 5° the small-angle formula itself is only ~0.05 % off the exact period.
    period = measured({"L": L, "g": g, "theta0": 5, "b": 0}, duration=30.0)["period_s"]
    assert period == pytest.approx(small_angle_period(L, g), rel=1e-3)


@pytest.mark.parametrize("theta0", [90, 150])
def test_large_angle_period_matches_elliptic_integral(theta0):
    period = measured({"L": 1.0, "theta0": theta0, "b": 0})["period_s"]
    assert period == pytest.approx(exact_period(1.0, 9.81, theta0), rel=1e-3)


def test_exact_period_known_ratio_at_90_degrees():
    # Textbook value: T(90°) / T₀ = 1.18034
    assert exact_period(1.0, 9.81, 90) / small_angle_period(1.0, 9.81) == pytest.approx(
        1.18034, abs=1e-5
    )


def test_period_does_not_depend_on_mass():
    light = measured({"m": 0.2, "theta0": 30, "b": 0})["period_s"]
    heavy = measured({"m": 5.0, "theta0": 30, "b": 0})["period_s"]
    assert light == pytest.approx(heavy, rel=1e-6)


# --- energy -------------------------------------------------------------------


def test_energy_conserved_without_damping():
    run = simulate(pendulum, {"theta0": 60, "b": 0}, duration=60.0)
    energy = run.signals["E"]
    drift = np.max(np.abs(energy - energy[0])) / energy[0]
    assert drift < 1e-4  # < 0.01 % over 60 s


def test_energy_decreases_monotonically_with_damping():
    run = simulate(pendulum, {"theta0": 60, "b": 0.05}, duration=30.0)
    energy = run.signals["E"]
    # dE/dt = −b·ω² ≤ 0; allow round-off noise when ω ≈ 0.
    assert np.all(np.diff(energy) <= 1e-12 * energy[0])
    assert energy[-1] < 0.5 * energy[0]


def test_energy_loss_metric_is_zero_without_damping():
    assert measured({"theta0": 30, "b": 0})["energy_loss_pct"] == pytest.approx(0, abs=1e-6)


# --- damping metrics ----------------------------------------------------------


def test_decay_ratio_matches_linear_theory():
    p = {"L": 1.0, "m": 1.0, "b": 0.02, "theta0": 5}
    m = measured(p, duration=30.0)
    env = pendulum.answers_env(pendulum.validate_params(p))
    # Amplitude ~ e^(−γt): ratio of successive peaks = e^(−γ·T).
    assert m["decay_ratio"] == pytest.approx(math.exp(-env["gamma"] * m["period_s"]), rel=1e-3)
    assert m["log_decrement"] == pytest.approx(env["delta"], rel=1e-2)


def test_no_decay_without_damping():
    assert measured({"theta0": 20, "b": 0})["decay_ratio"] == pytest.approx(1.0, abs=1e-6)


def test_metrics_none_when_pendulum_does_not_move():
    m = measured({"theta0": 0}, duration=2.0)
    assert m["period_s"] is None
    assert m["decay_ratio"] is None
    assert m["energy_loss_pct"] is None


# --- answers_env (used by lab-task grading) -----------------------------------


def test_answers_env_values():
    env = pendulum.answers_env(pendulum.validate_params({"L": 1.2, "theta0": 10}))
    assert env["L"] == 1.2
    assert env["T0"] == pytest.approx(2 * math.pi * math.sqrt(1.2 / 9.81))
    assert env["T_exact"] == pytest.approx(exact_period(1.2, 9.81, 10))
    assert env["T_exact_at"](90) / env["T0"] == pytest.approx(1.18034, abs=1e-5)
