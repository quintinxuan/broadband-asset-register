from datetime import datetime, timedelta, timezone

from app.services.auth import LoginRateLimiter


def test_limiter_blocks_sixth_failed_attempt_in_fifteen_minutes() -> None:
    limiter = LoginRateLimiter(max_attempts=5, window=timedelta(minutes=15))
    now = datetime(2026, 7, 19, tzinfo=timezone.utc)

    for _ in range(5):
        limiter.record_failure("192.0.2.1", "admin", now)

    assert limiter.is_blocked("192.0.2.1", "admin", now) is True
