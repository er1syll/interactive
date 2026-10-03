from app.core.ratelimit import SlidingWindowLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_blocks_after_limit_and_recovers_after_window():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=3, window_s=60, clock=clock)

    for _ in range(3):
        assert not limiter.blocked("a")
        limiter.hit("a")
    assert limiter.blocked("a")
    assert 1 <= limiter.retry_after("a") <= 61

    clock.now += 61
    assert not limiter.blocked("a")


def test_keys_are_independent_and_reset_works():
    limiter = SlidingWindowLimiter(limit=1, window_s=60, clock=FakeClock())
    limiter.hit("a")
    assert limiter.blocked("a")
    assert not limiter.blocked("b")

    limiter.reset("a")
    assert not limiter.blocked("a")


def test_old_hits_slide_out_one_by_one():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=2, window_s=10, clock=clock)
    limiter.hit("a")
    clock.now += 6
    limiter.hit("a")
    assert limiter.blocked("a")
    clock.now += 5  # first hit is now 11 s old
    assert not limiter.blocked("a")
