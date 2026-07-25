import pyotp
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.db import get_session
from app.models.broadband import Broadband
from app.models.base import Base
from app.main import create_app
from app.services.auth import create_admin


@pytest.fixture
def session() -> Session:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as database_session:
        yield database_session


@pytest.fixture
def authenticated_client(session: Session, tmp_path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("UPLOADS_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("PASSWORD_ENCRYPTION_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    client = TestClient(app, base_url="https://testserver", raise_server_exceptions=False)
    administrator = create_admin(session, "admin", "correct password")
    session.commit()
    login_page = client.get("/login")
    login_csrf_token = login_page.text.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]
    response = client.post(
        "/login",
        data={
            "username": administrator.username,
            "password": "correct password",
            "code": pyotp.TOTP(administrator.totp_secret).now(),
            "csrf_token": login_csrf_token,
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    yield client
    client.close()
    get_settings.cache_clear()


def test_authenticated_pages_use_chinese_user_facing_labels(
    authenticated_client: TestClient, session: Session
) -> None:
    broadband = Broadband(asset_code="BB-CN-001")
    session.add(broadband)
    session.commit()

    pages = {
        "/assignments": ("宽带分配", "管理宽带资产"),
        "/departments": ("部门管理", "新增部门"),
        "/rooms": ("直播间", "新增房间"),
        "/": ("直播间网络看板", "宽带资产"),
        "/transfer-history": ("转移历史", "暂无转移记录"),
        "/broadbands/new": ("新增宽带", "资产编号"),
        "/broadbands?q=not-found": ("没有找到匹配的启用宽带", "搜索"),
        f"/broadbands/{broadband.id}/transfer": ("转移宽带", "记录转移"),
    }
    english_labels = (
        "Broadband assignments",
        "Manage broadband assets",
        "Departments",
        "Department name",
        "Add department",
        "No departments",
        "No matching active broadband",
        "Transfer ",
        "Record transfer",
        "Primary",
        "Backup",
        "Unassigned",
    )

    for path, expected_labels in pages.items():
        response = authenticated_client.get(path)

        assert response.status_code == 200
        for label in expected_labels:
            assert label in response.text
        for label in english_labels:
            assert label not in response.text


def test_user_facing_http_errors_are_in_chinese(authenticated_client: TestClient) -> None:
    missing_asset = authenticated_client.get("/broadbands/missing/edit")
    missing_dashboard_asset = authenticated_client.get("/api/broadbands/missing/timeline")
    invalid_csrf = authenticated_client.post("/rooms", data={"name": "307", "room_type": "live"})

    assert missing_asset.json()["detail"] == "宽带不存在"
    assert missing_dashboard_asset.json()["detail"] == "宽带不存在"
    assert invalid_csrf.json()["detail"] == "CSRF 校验失败"
