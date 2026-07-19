from collections import defaultdict
from datetime import datetime, timedelta

import pyotp
from fastapi import Depends, HTTPException, Request
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.admin import Admin

password_hash = PasswordHash.recommended()


def hash_password(value: str) -> str:
    return password_hash.hash(value)


def verify_password(value: str, stored_hash: str) -> bool:
    return password_hash.verify(value, stored_hash)


def verify_totp(secret: str, code: str) -> bool:
    return pyotp.TOTP(secret).verify(code, valid_window=1)


def create_admin(session: Session, username: str, password: str) -> Admin:
    admin = Admin(username=username, password_hash=hash_password(password), totp_secret=pyotp.random_base32())
    session.add(admin)
    return admin


def authenticate_admin(session: Session, username: str, password: str, code: str) -> Admin | None:
    admin = session.scalar(select(Admin).where(Admin.username == username))
    if admin is None or not verify_password(password, admin.password_hash):
        return None
    return admin if verify_totp(admin.totp_secret, code) else None


def require_admin(request: Request, session: Session = Depends(get_session)) -> Admin:
    admin_id = request.session.get("admin_id")
    admin = session.get(Admin, admin_id) if admin_id else None
    if admin is None:
        raise HTTPException(status_code=401, detail="Administrator authentication required")
    return admin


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
