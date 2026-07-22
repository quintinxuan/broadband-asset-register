from datetime import datetime, timedelta, timezone

from app.services.auth import LoginRateLimiter


def test_limiter_blocks_sixth_failed_attempt_in_fifteen_minutes() -> None:
    limiter = LoginRateLimiter(max_attempts=5, window=timedelta(minutes=15))
    now = datetime(2026, 7, 19, tzinfo=timezone.utc)

    for _ in range(5):
        limiter.record_failure("192.0.2.1", "admin", now)

    assert limiter.is_blocked("192.0.2.1", "admin", now) is True


def test_unknown_precheck_does_not_create_a_failure_key() -> None:
    limiter = LoginRateLimiter(max_attempts=5, window=timedelta(minutes=15))
    now = datetime(2026, 7, 22, tzinfo=timezone.utc)

    assert limiter.is_blocked("192.0.2.20", "unknown", now) is False
    assert len(limiter._failures) == 0


def test_limiter_prunes_all_expired_keys_on_access() -> None:
    limiter = LoginRateLimiter(max_attempts=5, window=timedelta(minutes=15))
    expired_at = datetime(2026, 7, 22, tzinfo=timezone.utc)
    now = expired_at + timedelta(minutes=15)
    limiter.record_failure("192.0.2.1", "first", expired_at)
    limiter.record_failure("192.0.2.2", "second", expired_at)

    assert limiter.is_blocked("192.0.2.20", "unknown", now) is False
    assert len(limiter._failures) == 0


def test_limiter_caps_distinct_failure_keys_and_evicts_least_recently_used() -> None:
    limiter = LoginRateLimiter(max_attempts=5, window=timedelta(minutes=15))
    now = datetime(2026, 7, 22, tzinfo=timezone.utc)
    for index in range(1024):
        limiter.record_failure(f"192.0.2.{index}", "admin", now)

    assert limiter.is_blocked("192.0.2.0", "admin", now) is False
    limiter.record_failure("198.51.100.1", "admin", now)

    assert len(limiter._failures) == 1024
    assert ("192.0.2.0", "admin") in limiter._failures
    assert ("192.0.2.1", "admin") not in limiter._failures
    assert ("198.51.100.1", "admin") in limiter._failures


def test_blocked_check_reports_only_the_first_transition_in_each_window() -> None:
    limiter = LoginRateLimiter(max_attempts=5, window=timedelta(minutes=15))
    now = datetime(2026, 7, 22, tzinfo=timezone.utc)
    for _ in range(5):
        limiter.record_failure("192.0.2.1", "admin", now)

    assert limiter.check_blocked("192.0.2.1", "admin", now) == (True, True)
    assert limiter.check_blocked("192.0.2.1", "admin", now) == (True, False)

    next_window = now + timedelta(minutes=15)
    assert limiter.check_blocked("192.0.2.1", "admin", next_window) == (False, False)
    for _ in range(5):
        limiter.record_failure("192.0.2.1", "admin", next_window)
    assert limiter.check_blocked("192.0.2.1", "admin", next_window) == (True, True)
