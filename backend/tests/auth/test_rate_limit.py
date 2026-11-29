from app.auth.rate_limit import LoginRateLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def make_limiter(clock: FakeClock) -> LoginRateLimiter:
    return LoginRateLimiter(max_attempts=3, window_seconds=60, clock=clock)


def test_attempts_up_to_the_limit_are_allowed() -> None:
    limiter = make_limiter(FakeClock())

    assert [limiter.attempt("a") for _ in range(3)] == [None, None, None]


def test_attempt_over_the_limit_is_refused_with_the_wait_in_seconds() -> None:
    clock = FakeClock()
    limiter = make_limiter(clock)
    limiter.attempt("a")  # t = 0, leaves the window at t = 60
    clock.advance(10)
    limiter.attempt("a")
    limiter.attempt("a")

    clock.advance(5.5)  # t = 15.5

    assert limiter.attempt("a") == 45  # 44.5 s left, rounded up


def test_refused_attempts_do_not_extend_the_block() -> None:
    clock = FakeClock()
    limiter = make_limiter(clock)
    for _ in range(3):
        limiter.attempt("a")

    clock.advance(59)
    assert limiter.attempt("a") == 1
    clock.advance(1)

    assert limiter.attempt("a") is None


def test_window_slides_one_attempt_at_a_time() -> None:
    clock = FakeClock()
    limiter = make_limiter(clock)
    for _ in range(3):  # t = 0, 20, 40
        limiter.attempt("a")
        clock.advance(20)

    # t = 60: only the first attempt has left the window, so one slot is free.
    assert limiter.attempt("a") is None
    assert limiter.attempt("a") == 20


def test_keys_are_counted_separately() -> None:
    limiter = make_limiter(FakeClock())
    for _ in range(3):
        limiter.attempt("a")

    assert limiter.attempt("a") is not None
    assert limiter.attempt("b") is None


def test_reset_clears_the_count_for_that_key_only() -> None:
    limiter = make_limiter(FakeClock())
    for key in ("a", "b"):
        for _ in range(3):
            limiter.attempt(key)

    limiter.reset("a")

    assert limiter.attempt("a") is None
    assert limiter.attempt("b") is not None


def test_keys_with_no_recent_attempt_are_forgotten() -> None:
    # The limiter lives as long as the process; it must not grow with every
    # address that ever tried to log in.
    clock = FakeClock()
    limiter = make_limiter(clock)
    for key in ("a", "b", "c"):
        limiter.attempt(key)
    assert len(limiter) == 3

    clock.advance(61)
    limiter.attempt("d")

    assert len(limiter) == 1
