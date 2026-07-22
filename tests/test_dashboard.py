from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyotp
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.db import get_session
from app.main import create_app
from app.models import admin, allocation, audit, broadband, catalog  # noqa: F401
from app.models.allocation import Assignment, Transfer
from app.models.audit import AuditEvent
from app.models.base import Base
from app.models.broadband import Broadband
from app.models.catalog import Department, Room, RoomType
from app.services.auth import create_admin


@pytest.fixture
def session() -> Session:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as database_session:
        yield database_session


@pytest.fixture
def authenticated_client(session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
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


@pytest.fixture
def broadband_with_two_transfers(session: Session) -> Broadband:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    broadband = Broadband(asset_code="BB-001", encrypted_password="never-render-this")
    department = Department(name="Operations")
    room_304 = Room(name="304", room_type=RoomType.LIVE)
    room_305 = Room(name="305", room_type=RoomType.LIVE)
    room_306 = Room(name="306", room_type=RoomType.LIVE)
    session.add_all([broadband, department, room_304, room_305, room_306])
    session.flush()

    first = Assignment(
        broadband_id=broadband.id,
        room_id=room_304.id,
        department_id=department.id,
        line_role="primary",
        starts_at=now - timedelta(days=45),
        ends_at=now - timedelta(days=20),
    )
    second = Assignment(
        broadband_id=broadband.id,
        room_id=room_305.id,
        department_id=department.id,
        line_role="backup",
        starts_at=now - timedelta(days=20),
        ends_at=now - timedelta(days=5),
    )
    current = Assignment(
        broadband_id=broadband.id,
        room_id=room_306.id,
        department_id=department.id,
        line_role="primary",
        starts_at=now - timedelta(days=5),
    )
    session.add_all([first, second, current])
    session.flush()
    session.add_all(
        [
            Transfer(
                old_assignment_id=first.id,
                new_assignment_id=second.id,
                reason="move to 305",
                occurred_at=now - timedelta(days=20),
                operator_id="admin-1",
            ),
            Transfer(
                old_assignment_id=second.id,
                new_assignment_id=current.id,
                reason="move to 306",
                occurred_at=now - timedelta(days=5),
                operator_id="admin-1",
            ),
        ]
    )
    session.commit()
    return broadband


def test_timeline_reports_current_room_and_recent_moves(
    authenticated_client: TestClient, broadband_with_two_transfers: Broadband
) -> None:
    response = authenticated_client.get(f"/api/broadbands/{broadband_with_two_transfers.id}/timeline")

    payload = response.json()
    assert response.status_code == 200
    assert payload["current_room"] == "306"
    assert payload["recent_transfer_count"] == 2
    assert payload["has_conflict"] is False
    assert [segment["room"] for segment in payload["segments"]] == ["304", "305", "306"]
    assert payload["segments"][-1]["line_role"] == "primary"
    assert "never-render-this" not in response.text


def test_transfer_history_shows_a_password_safe_transfer_chain(
    authenticated_client: TestClient, broadband_with_two_transfers: Broadband
) -> None:
    response = authenticated_client.get("/transfer-history")

    assert response.status_code == 200
    assert broadband_with_two_transfers.asset_code in response.text
    assert "304" in response.text
    assert "305" in response.text
    assert "move to 305" in response.text
    assert "never-render-this" not in response.text


def test_transfer_history_labels_an_initial_assignment(
    authenticated_client: TestClient, session: Session, broadband_with_two_transfers: Broadband
) -> None:
    first_assignment = (
        session.query(Assignment)
        .filter_by(broadband_id=broadband_with_two_transfers.id)
        .order_by(Assignment.starts_at)
        .first()
    )
    assert first_assignment is not None
    session.add(
        Transfer(
            old_assignment_id=None,
            new_assignment_id=first_assignment.id,
            reason="initial assignment",
            occurred_at=first_assignment.starts_at,
            operator_id="admin-1",
        )
    )
    session.commit()

    response = authenticated_client.get("/transfer-history")

    assert response.status_code == 200
    assert "初始分配" in response.text


def test_dashboard_page_uses_htmx_to_replace_timeline_panel(
    authenticated_client: TestClient, broadband_with_two_transfers: Broadband
) -> None:
    page = authenticated_client.get("/")
    fragment = authenticated_client.get(
        f"/api/broadbands/{broadband_with_two_transfers.id}/timeline", headers={"HX-Request": "true"}
    )

    assert page.status_code == 200
    assert 'id="timeline-panel"' in page.text
    assert 'src="/static/vendor/htmx-2.0.4.min.js"' in page.text
    dashboard_script = authenticated_client.get("/static/dashboard.js")
    assert dashboard_script.status_code == 200
    assert "/api/broadbands/" in dashboard_script.text
    assert "never-render-this" not in page.text
    assert fragment.status_code == 200
    assert 'id="timeline-panel"' in fragment.text
    assert "306" in fragment.text
    assert "primary" in fragment.text


def test_assignment_management_shows_current_primary_and_unassigned_rooms(
    authenticated_client: TestClient, broadband_with_two_transfers: Broadband
) -> None:
    response = authenticated_client.get("/assignments")

    assert response.status_code == 200
    assert "304" in response.text
    assert "306" in response.text
    assert broadband_with_two_transfers.asset_code in response.text
    assert f'/broadbands/{broadband_with_two_transfers.id}/transfer' in response.text
    assert "Unassigned" in response.text


def test_assignment_management_renders_all_and_only_current_role_assignments(
    authenticated_client: TestClient, session: Session
) -> None:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    department = Department(name="Assignment display")
    assigned_room = Room(name="401", room_type=RoomType.LIVE)
    unassigned_room = Room(name="402", room_type=RoomType.LIVE)
    primary = Broadband(asset_code="BB-PRIMARY", encrypted_password="never-render-this")
    backup_a = Broadband(asset_code="BB-BACKUP-A", encrypted_password="never-render-this")
    backup_b = Broadband(asset_code="BB-BACKUP-B", encrypted_password="never-render-this")
    ended_backup = Broadband(asset_code="BB-BACKUP-ENDED", is_active=False)
    future_backup = Broadband(asset_code="BB-BACKUP-FUTURE", is_active=False)
    session.add_all(
        [
            department,
            assigned_room,
            unassigned_room,
            primary,
            backup_a,
            backup_b,
            ended_backup,
            future_backup,
        ]
    )
    session.flush()
    session.add_all(
        [
            Assignment(
                broadband_id=primary.id,
                room_id=assigned_room.id,
                department_id=department.id,
                line_role="primary",
                starts_at=now - timedelta(hours=2),
            ),
            Assignment(
                broadband_id=backup_b.id,
                room_id=assigned_room.id,
                department_id=department.id,
                line_role="backup",
                starts_at=now - timedelta(hours=2),
            ),
            Assignment(
                broadband_id=backup_a.id,
                room_id=assigned_room.id,
                department_id=department.id,
                line_role="backup",
                starts_at=now - timedelta(hours=2),
            ),
            Assignment(
                broadband_id=ended_backup.id,
                room_id=assigned_room.id,
                department_id=department.id,
                line_role="backup",
                starts_at=now - timedelta(days=2),
                ends_at=now - timedelta(hours=1),
            ),
            Assignment(
                broadband_id=future_backup.id,
                room_id=assigned_room.id,
                department_id=department.id,
                line_role="backup",
                starts_at=now + timedelta(hours=1),
            ),
        ]
    )
    session.commit()

    response = authenticated_client.get("/assignments")

    assert response.status_code == 200
    room_table = response.text.split('<th>Live room</th>', 1)[1]
    for broadband in (primary, backup_a, backup_b):
        assert f'/broadbands/{broadband.id}/transfer' in room_table
    assert room_table.index("BB-BACKUP-A") < room_table.index("BB-BACKUP-B")
    assert "BB-BACKUP-ENDED" not in room_table
    assert "BB-BACKUP-FUTURE" not in room_table
    assert "Unassigned" in room_table
    assert "never-render-this" not in response.text


def test_audit_page_shows_recent_events_without_rendering_metadata(
    authenticated_client: TestClient, session: Session
) -> None:
    session.add(
        AuditEvent(
            action="broadband.transfer",
            entity_type="broadband",
            entity_id="broadband-1",
            actor_id="admin-1",
            metadata_json={"password": "never-render-this"},
        )
    )
    session.commit()

    response = authenticated_client.get("/audit-events")

    assert response.status_code == 200
    assert "broadband.transfer" in response.text
    assert "broadband-1" in response.text
    assert "never-render-this" not in response.text


def test_dashboard_uses_a_local_htmx_asset_and_a_strict_content_security_policy(
    authenticated_client: TestClient, broadband_with_two_transfers: Broadband
) -> None:
    response = authenticated_client.get("/")

    assert response.status_code == 200
    assert 'src="/static/vendor/htmx-2.0.4.min.js"' in response.text
    assert 'src="/static/dashboard.js"' in response.text
    assert "onchange=" not in response.text
    assert "unpkg.com" not in response.text
    assert response.headers["content-security-policy"] == (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "connect-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
    )
    asset = authenticated_client.get("/static/vendor/htmx-2.0.4.min.js")
    assert asset.status_code == 200
    assert "htmx" in asset.text.lower()


def test_timeline_marks_only_overlapping_assignment_history_as_a_conflict(
    authenticated_client: TestClient, session: Session, broadband_with_two_transfers: Broadband
) -> None:
    latest_assignment = session.query(Assignment).filter_by(broadband_id=broadband_with_two_transfers.id).order_by(
        Assignment.starts_at.desc()
    ).first()
    assert latest_assignment is not None
    session.add(
        Assignment(
            broadband_id=broadband_with_two_transfers.id,
            room_id=latest_assignment.room_id,
            department_id=latest_assignment.department_id,
            line_role="backup",
            starts_at=latest_assignment.starts_at + timedelta(days=1),
        )
    )
    session.commit()

    response = authenticated_client.get(f"/api/broadbands/{broadband_with_two_transfers.id}/timeline")

    assert response.status_code == 200
    assert response.json()["has_conflict"] is True


def test_timeline_requires_an_authenticated_administrator(broadband_with_two_transfers: Broadband) -> None:
    client = TestClient(create_app(), raise_server_exceptions=False)

    response = client.get(f"/api/broadbands/{broadband_with_two_transfers.id}/timeline")

    assert response.status_code == 401


def test_transfer_history_requires_an_authenticated_administrator() -> None:
    client = TestClient(create_app(), raise_server_exceptions=False)

    response = client.get("/transfer-history")

    assert response.status_code == 401
