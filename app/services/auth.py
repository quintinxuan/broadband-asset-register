from collections import defaultdict
from datetime import datetime, timedelta

import pyotp
from pwdlib import PasswordHash

password_hash = PasswordHash.recommended()


def hash_password(value: str) -> str:
    return password_hash.hash(value)


def verify_password(value: str, stored_hash: str) -> bool:
    return password_hash.verify(value, stored_hash)


def verify_totp(secret: str, code: str) -> bool:
    return pyotp.TOTP(secret).verify(code, valid_window=1)


class LoginRateLimiter:
    def __init__(self, max_attempts: int, window: timedelta) -> None:
        self.max_attempts = max_attempts
        self.window = window
        self._failures: dict[tuple[str, str], list[datetime]] = defaultdict(list)

    def record_failure(self, client_ip: str, username: str, now: datetime) -> None:
        key = (client_ip, username)
        self._failures[key] = [attempt for attempt in self._failures[key] if attempt > now - self.window]
        self._failures[key].append(now)

    def is_blocked(self, client_ip: str, username: str, now: datetime) -> bool:
        key = (client_ip, username)
        self._failures[key] = [attempt for attempt in self._failures[key] if attempt > now - self.window]
        return len(self._failures[key]) >= self.max_attempts
