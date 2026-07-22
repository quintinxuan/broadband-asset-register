from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from threading import Lock

import pyotp
from fastapi import Depends, HTTPException, Request
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.admin import Admin

password_hash = PasswordHash.recommended()
MAX_TRACKED_FAILURE_KEYS = 1024


def hash_password(value: str) -> str:
    return password_hash.hash(value)


def verify_password(value: str, stored_hash: str) -> bool:
    return password_hash.verify(value, stored_hash)


def create_admin(session: Session, username: str, password: str) -> Admin:
    admin = Admin(username=username, password_hash=hash_password(password), totp_secret=pyotp.random_base32())
    session.add(admin)
    return admin


def authenticate_admin(session: Session, username: str, password: str, code: str | None = None) -> Admin | None:
    admin = session.scalar(select(Admin).where(Admin.username == username))
    if admin is None or not verify_password(password, admin.password_hash):
        return None
    return admin


def require_admin(request: Request, session: Session = Depends(get_session)) -> Admin:
    admin_id = request.session.get("admin_id")
    admin = session.get(Admin, admin_id) if admin_id else None
    if admin is None:
        raise HTTPException(status_code=401, detail="Administrator authentication required")
    return admin


@dataclass
class _FailureWindow:
    attempts: list[datetime] = field(default_factory=list)
    blocked_reported: bool = False


class LoginRateLimiter:
    def __init__(self, max_attempts: int, window: timedelta) -> None:
        self.max_attempts = max_attempts
        self.window = window
        self._failures: OrderedDict[tuple[str, str], _FailureWindow] = OrderedDict()
        self._lock = Lock()

    def _prune_expired(self, now: datetime) -> None:
        cutoff = now - self.window
        for key, failure_window in list(self._failures.items()):
            failure_window.attempts = [attempt for attempt in failure_window.attempts if attempt > cutoff]
            if not failure_window.attempts:
                del self._failures[key]
            elif len(failure_window.attempts) < self.max_attempts:
                failure_window.blocked_reported = False

    def record_failure(self, client_ip: str, username: str, now: datetime) -> None:
        key = (client_ip, username)
        with self._lock:
            self._prune_expired(now)
            failure_window = self._failures.get(key)
            if failure_window is None:
                if len(self._failures) >= MAX_TRACKED_FAILURE_KEYS:
                    self._failures.popitem(last=False)
                failure_window = _FailureWindow()
                self._failures[key] = failure_window
            else:
                self._failures.move_to_end(key)
            failure_window.attempts.append(now)

    def check_blocked(self, client_ip: str, username: str, now: datetime) -> tuple[bool, bool]:
        key = (client_ip, username)
        with self._lock:
            self._prune_expired(now)
            failure_window = self._failures.get(key)
            if failure_window is None:
                return False, False
            self._failures.move_to_end(key)
            blocked = len(failure_window.attempts) >= self.max_attempts
            transitioned = blocked and not failure_window.blocked_reported
            if transitioned:
                failure_window.blocked_reported = True
            return blocked, transitioned

    def is_blocked(self, client_ip: str, username: str, now: datetime) -> bool:
        blocked, _ = self.check_blocked(client_ip, username, now)
        return blocked
