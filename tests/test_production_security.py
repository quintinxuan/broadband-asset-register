import asyncio
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyotp
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.config import Settings
from app.db import get_session
from app.main import create_app
from app.models import admin, allocation, audit, broadband, catalog  # noqa: F401
from app.models.audit import AuditEvent
from app.models.base import Base
from app.services.auth import LoginRateLimiter, create_admin


def _forwarded_client_host(peer_host: str, forwarded_for: str) -> str:
    observed: dict[str, str] = {}

    async def capture_client(scope, receive, send) -> None:
        observed["host"] = scope["client"][0]

    proxy = ProxyHeadersMiddleware(capture_client, trusted_hosts="172.28.0.0/24")
    scope = {
        "type": "http",
        "scheme": "http",
        "headers": [(b"x-forwarded-for", forwarded_for.encode())],
        "client": (peer_host, 38120),
    }

    asyncio.run(proxy(scope, lambda: None, lambda message: None))
    return observed["host"]


def test_trusted_caddy_forwarding_keeps_rate_limit_keys_distinct_and_ignores_untrusted_headers() -> None:
    first_client = _forwarded_client_host("172.28.0.4", "198.51.100.10")
    second_client = _forwarded_client_host("172.28.0.4", "198.51.100.11")
    spoofing_peer = _forwarded_client_host("198.51.100.200", "203.0.113.77")
    limiter = LoginRateLimiter(max_attempts=1, window=timedelta(minutes=15))
    now = datetime.now(timezone.utc)
    limiter.record_failure(first_client, "admin", now)

    assert first_client == "198.51.100.10"
    assert second_client == "198.51.100.11"
    assert limiter.is_blocked(first_client, "admin", now) is True
    assert limiter.is_blocked(second_client, "admin", now) is False
    assert spoofing_peer == "198.51.100.200"
    assert '--forwarded-allow-ips=172.28.0.0/24' in Path("Dockerfile").read_text(encoding="utf-8")
    caddyfile = Path("deploy/Caddyfile").read_text(encoding="utf-8")
    assert "header_up -X-Forwarded-For" in caddyfile
    assert "header_up X-Forwarded-For {http.request.remote.host}" in caddyfile


def test_login_outcomes_are_audited_without_credentials() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        administrator = create_admin(session, "admin", "correct password")
        session.commit()
        code = pyotp.TOTP(administrator.totp_secret).now()
        app = create_app()
        app.dependency_overrides[get_session] = lambda: session
        client = TestClient(app, base_url="https://testserver")
        csrf_token = client.get("/login").text.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]

        assert client.post(
            "/login",
            data={"username": "admin", "password": "correct password", "code": code, "csrf_token": csrf_token},
            follow_redirects=False,
        ).status_code == 303
        assert client.get("/").status_code == 200
        assert client.post(
            "/login",
            data={"username": "admin", "password": "incorrect password", "code": "000000", "csrf_token": csrf_token},
            follow_redirects=False,
        ).status_code == 303
        for _ in range(5):
            client.post(
                "/login",
                data={"username": "limited", "password": "not-recorded", "code": "000000", "csrf_token": csrf_token},
                follow_redirects=False,
            )
        sixth_response = client.post(
            "/login",
            data={"username": "limited", "password": "not-recorded", "code": "000000", "csrf_token": csrf_token},
            follow_redirects=False,
        )
        seventh_response = client.post(
            "/login",
            data={"username": "limited", "password": "not-recorded", "code": "000000", "csrf_token": csrf_token},
            follow_redirects=False,
        )

        events = list(session.scalars(select(AuditEvent).order_by(AuditEvent.action)))

    assert sixth_response.status_code == seventh_response.status_code == 303
    assert sixth_response.headers["location"] == seventh_response.headers["location"] == "/login?error=1"
    assert [event.action for event in events].count("auth.login.failure") == 6
    assert [event.action for event in events].count("auth.login.rate_limited") == 1
    assert [event.action for event in events].count("auth.login.success") == 1
    assert all("password" not in event.metadata_json and "code" not in event.metadata_json for event in events)
    assert all("correct password" not in str(event.metadata_json) and "not-recorded" not in str(event.metadata_json) for event in events)


@pytest.mark.parametrize(
    ("secret_key", "password_encryption_key"),
    [
        ("change-me-before-deployment", Fernet.generate_key().decode()),
        ("a" * 32, Fernet.generate_key().decode()),
        (secrets.token_urlsafe(48), "not-a-fernet-key"),
    ],
)
def test_production_settings_reject_placeholder_or_invalid_secrets(
    secret_key: str, password_encryption_key: str
) -> None:
    with pytest.raises(ValidationError, match="secret_key|password_encryption_key"):
        Settings(app_env="production", secret_key=secret_key, password_encryption_key=password_encryption_key)


def test_production_settings_accept_generated_secrets() -> None:
    settings = Settings(
        app_env="production",
        secret_key=secrets.token_urlsafe(48),
        password_encryption_key=Fernet.generate_key().decode(),
        domain="broadband.botuzhiyue.com",
    )

    assert settings.app_env == "production"
    assert settings.domain == "broadband.botuzhiyue.com"


@pytest.mark.parametrize(
    ("secret_key", "password_encryption_key"),
    [
        ("change-me-before-deployment", Fernet.generate_key().decode()),
        (secrets.token_urlsafe(48), "not-a-fernet-key"),
    ],
)
def test_development_settings_reject_placeholder_or_invalid_secrets(
    secret_key: str, password_encryption_key: str
) -> None:
    with pytest.raises(ValidationError, match="secret_key|password_encryption_key"):
        Settings(app_env="development", secret_key=secret_key, password_encryption_key=password_encryption_key)


def test_test_settings_allow_test_specific_secrets() -> None:
    settings = Settings(
        app_env="test",
        secret_key="test-only-secret",
        password_encryption_key="test-only-key",
    )

    assert settings.app_env == "test"
