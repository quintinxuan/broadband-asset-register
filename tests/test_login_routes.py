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
    assert "管理员登录" in response.text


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
        client = TestClient(app)
        response = client.post("/login", data={"username": "admin", "password": "correct password", "code": code}, follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/"
