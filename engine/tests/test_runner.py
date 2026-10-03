"""RunLoop with a fake clock: pacing, controls, metrics, failure handling."""

import asyncio
import itertools

import pytest

from twinlab_engine.models.pendulum import Pendulum, exact_period
from twinlab_engine.runner import Frame, RunLoop, RunStatus


class FakeTime:
    """Clock and sleep that advance instantly, so a 60 s run takes milliseconds."""

    def __init__(self) -> None:
        self.now = 100.0
        self.slept: list[float] = []

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds
        await asyncio.sleep(0)


def make_loop(params=None, *, fake=None, stop_at=None, **kwargs):
    fake = fake or FakeTime()
    frames: list[Frame] = []
    loop: RunLoop

    async def on_frame(frame: Frame) -> None:
        frames.append(frame)
        if stop_at is not None and frame.t >= stop_at:
            loop.stop()

    loop = RunLoop(
        Pendulum(),
        params or {},
        on_frame=on_frame,
        clock=fake.clock,
        sleep=fake.sleep,
        **kwargs,
    )
    return loop, frames, fake


async def test_frames_are_paced_in_real_time():
    loop, frames, fake = make_loop(stop_at=2.0)
    result = await loop.run()

    assert result.status is RunStatus.STOPPED
    assert frames[0].t == 0.0
    assert all(b.t > a.t for a, b in itertools.pairwise(frames))
    # 33 physics steps of 1 ms per frame -> ~30 fps, sim time == wall time.
    assert frames[1].t == pytest.approx(0.033)
    assert loop.frame_rate == pytest.approx(30.3, abs=0.1)
    assert sum(fake.slept) == pytest.approx(frames[-1].t, abs=0.05)
    assert set(frames[0].values) == {"theta", "omega", "Ek", "Ep", "E"}


async def test_time_scale_runs_faster_than_wall_time():
    loop, frames, fake = make_loop(stop_at=10.0, time_scale=10)
    await loop.run()
    assert loop.frame_rate == pytest.approx(30.03, abs=0.1)
    assert frames[-1].t == pytest.approx(10 * sum(fake.slept), rel=0.02)


async def test_metrics_period_matches_exact_period():
    params = {"L": 1.2, "theta0": 10, "b": 0}
    loop, _, _ = make_loop(params, stop_at=12.0)
    result = await loop.run()
    expected = exact_period(1.2, 9.81, 10)
    assert result.metrics["period_s"] == pytest.approx(expected, rel=1e-3)


async def test_live_parameter_change_applies_on_next_frame():
    loop, frames, _ = make_loop({"b": 0, "theta0": 30})
    task = asyncio.create_task(loop.run())
    while not frames or frames[-1].t < 2.0:
        await asyncio.sleep(0)
    energy_before = frames[-1].values["E"]
    loop.set_params({"b": 0.3})
    while frames[-1].t < 6.0:
        await asyncio.sleep(0)
    loop.stop()
    result = await task

    assert loop.params["b"] == 0.3
    assert frames[-1].values["E"] < 0.5 * energy_before
    assert result.metrics["energy_loss_pct"] > 50


async def test_invalid_live_change_raises_and_is_not_applied():
    loop, _, _ = make_loop()
    with pytest.raises(ValueError):
        loop.set_params({"b": 99})
    assert loop.params["b"] == 0.02


async def test_pause_freezes_simulation_time():
    loop, frames, fake = make_loop()
    task = asyncio.create_task(loop.run())
    while not frames or frames[-1].t < 1.0:
        await asyncio.sleep(0)
    loop.pause()
    await asyncio.sleep(0)
    paused_count, paused_t = len(frames), loop.t
    fake.now += 30  # half a minute of wall time passes
    for _ in range(20):
        await asyncio.sleep(0)
    assert len(frames) == paused_count
    assert loop.t == paused_t
    assert loop.status is RunStatus.PAUSED

    loop.resume()
    while frames[-1].t < paused_t + 1.0:
        await asyncio.sleep(0)
    loop.stop()
    await task
    # After resuming, frames continue from where they stopped (no 30 s jump).
    assert frames[paused_count].t == pytest.approx(paused_t + 0.033, abs=0.034)


async def test_stop_while_paused_finishes():
    loop, frames, _ = make_loop()
    task = asyncio.create_task(loop.run())
    while not frames:
        await asyncio.sleep(0)
    loop.pause()
    loop.stop()
    result = await asyncio.wait_for(task, 1)
    assert result.status is RunStatus.STOPPED


async def test_max_sim_time_stops_the_run():
    loop, frames, _ = make_loop(max_sim_time=3.0)
    result = await loop.run()
    assert result.status is RunStatus.STOPPED
    assert 3.0 <= frames[-1].t < 3.1


async def test_falling_behind_drops_the_backlog():
    fake = FakeTime()
    jumped = False

    async def slow_consumer(frame: Frame) -> None:
        nonlocal jumped
        if frame.t > 1.0 and not jumped:
            fake.now += 10  # e.g. the laptop slept for 10 s
            jumped = True

    loop = RunLoop(
        Pendulum(),
        {},
        on_frame=slow_consumer,
        clock=fake.clock,
        sleep=fake.sleep,
        max_sim_time=3.0,
    )
    await loop.run()
    # No burst of ~300 catch-up frames: simulation stays tied to frames, not to the jump.
    assert loop.t == pytest.approx(3.0, abs=0.04)


async def test_consumer_error_fails_the_run_but_returns_a_result():
    async def broken(frame: Frame) -> None:
        if frame.t > 0.5:
            raise RuntimeError("database gone")

    fake = FakeTime()
    loop = RunLoop(Pendulum(), {}, on_frame=broken, clock=fake.clock, sleep=fake.sleep)
    result = await loop.run()
    assert result.status is RunStatus.FAILED
    assert "database gone" in result.error


def test_bad_arguments():
    with pytest.raises(ValueError):
        RunLoop(Pendulum(), {}, on_frame=None, frame_rate=0)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        RunLoop(Pendulum(), {"L": 50}, on_frame=None)  # type: ignore[arg-type]


async def test_pause_before_the_loop_starts_is_not_lost():
    loop, frames, _ = make_loop()
    loop.pause()  # e.g. the student's tab closed right after "start"
    task = asyncio.create_task(loop.run())
    for _ in range(20):
        await asyncio.sleep(0)
    assert [f.t for f in frames] == [0.0]  # only the initial frame
    assert loop.status is RunStatus.PAUSED
    loop.stop()
    assert (await asyncio.wait_for(task, 1)).status is RunStatus.STOPPED
