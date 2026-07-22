from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import get_session
from app.main import create_app
from app.models import admin, allocation, audit, broadband, catalog  # noqa: F401
from app.models.base import Base
from app.services.auth import create_admin


def test_login_page_is_available() -> None:
    response = TestClient(create_app()).get("/login")

    assert response.status_code == 200
    assert '<form action="/login" method="post">' in response.text
    assert 'name="username"' in response.text
    assert 'name="password"' in response.text
    assert 'name="code"' not in response.text
    assert 'name="csrf_token"' in response.text


def test_logout_redirects_to_login() -> None:
    response = TestClient(create_app()).post("/logout", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_login_writes_admin_session_after_valid_credentials() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        admin = create_admin(session, "admin", "correct password")
        session.commit()
        code = __import__("pyotp").TOTP(admin.totp_secret).now()
        app = create_app()
        app.dependency_overrides[get_session] = lambda: session
        client = TestClient(app, base_url="https://testserver")
        login_page = client.get("/login")
        csrf_token = login_page.text.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]
        response = client.post("/login", data={"username": "admin", "password": "correct password", "code": code, "csrf_token": csrf_token}, follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_failed_login_displays_a_generic_error_message() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        create_admin(session, "admin", "correct password")
        session.commit()
        app = create_app()
        app.dependency_overrides[get_session] = lambda: session
        client = TestClient(app, base_url="https://testserver")
        login_page = client.get("/login")
        csrf_token = login_page.text.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]
        response = client.post(
            "/login",
            data={"username": "admin", "password": "wrong password", "csrf_token": csrf_token},
            follow_redirects=True,
        )

    assert response.status_code == 200
    assert "用户名或密码错误" in response.text


def test_login_rejects_a_request_without_a_csrf_token() -> None:
    response = TestClient(create_app()).post("/login", data={"username": "admin", "password": "not-used", "code": "000000"})

    assert response.status_code == 403
