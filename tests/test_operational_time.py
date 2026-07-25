from datetime import datetime, timezone
from pathlib import Path
import re

import pyotp
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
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


CHECK_TIME = datetime(2026, 7, 19, 16, 0, tzinfo=timezone.utc)


class FrozenDateTime(datetime):
    @classmethod
    def now(cls, tz: timezone | None = None) -> datetime:
        return CHECK_TIME if tz is None else CHECK_TIME.astimezone(tz)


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
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', login_page.text)
    assert csrf is not None
    response = client.post(
        "/login",
        data={
            "username": administrator.username,
            "password": "correct password",
            "code": pyotp.TOTP(administrator.totp_secret).now(),
            "csrf_token": csrf.group(1),
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    yield client
    client.close()
    get_settings.cache_clear()


def _csrf(client: TestClient, path: str) -> str:
    response = client.get(path)
    assert response.status_code == 200
    match = re.search(r'name="csrf_token" value="([^"]+)"', response.text)
    assert match is not None
    return match.group(1)


def test_transfer_conflict_returns_to_form_with_a_safe_message(
    authenticated_client: TestClient, session: Session
) -> None:
    broadband = Broadband(asset_code="BB-TRANSFER-FEEDBACK")
    existing_target_broadband = Broadband(asset_code="BB-EXISTING-TARGET-PRIMARY")
    department = Department(name="Operations")
    source_room = Room(name="305", room_type=RoomType.LIVE)
    target_room = Room(name="306", room_type=RoomType.LIVE)
    session.add_all([broadband, existing_target_broadband, department, source_room, target_room])
    session.flush()
    session.add_all(
        [
            Assignment(
                broadband_id=broadband.id,
                room_id=source_room.id,
                department_id=department.id,
                line_role="primary",
                starts_at=datetime(2026, 7, 19, 15, 0),
            ),
            Assignment(
                broadband_id=existing_target_broadband.id,
                room_id=target_room.id,
                department_id=department.id,
                line_role="primary",
                starts_at=datetime(2026, 7, 19, 15, 0),
            ),
        ]
    )
    session.commit()

    assignment_count_before = session.query(Assignment).count()
    transfer_count_before = session.query(Transfer).count()
    audit_count_before = session.query(AuditEvent).count()
    response = authenticated_client.post(
        f"/broadbands/{broadband.id}/transfer",
        data={
            "csrf_token": _csrf(authenticated_client, f"/broadbands/{broadband.id}/transfer"),
            "target_room_id": target_room.id,
            "target_department_id": department.id,
            "line_role": "primary",
            "occurred_at": "2026-07-20T00:30",
            "reason": "conflict test",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    location = f"/broadbands/{broadband.id}/transfer?error=primary-conflict"
    assert response.headers["location"] == location

    response = authenticated_client.get(location)

    assert response.status_code == 200
    assert "\u8be5\u76f4\u64ad\u95f4\u5df2\u6709\u4e3b\u7ebf" in response.text
    assert "live room already has an active primary line" not in response.text
    assert session.query(Assignment).count() == assignment_count_before
    assert session.query(Transfer).count() == transfer_count_before
    assert session.query(AuditEvent).count() == audit_count_before


def test_china_wall_time_transfer_keeps_dashboard_deactivation_and_current_export_consistent(
    authenticated_client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """00:30 in Shanghai is the prior UTC day; every operational view uses that instant."""
    import app.routers.assignments as assignments_router
    import app.routers.broadbands as broadbands_router
    import app.routers.dashboard as dashboard_router
    import app.services.exports as exports_service

    for module in (assignments_router, broadbands_router, dashboard_router, exports_service):
        monkeypatch.setattr(module, "utc_now", lambda: CHECK_TIME, raising=False)
    for module in (assignments_router, broadbands_router, exports_service):
        monkeypatch.setattr(module, "datetime", FrozenDateTime, raising=False)

    broadband = Broadband(asset_code="BB-CN-UTC")
    department = Department(name="Operations")
    old_room = Room(name="305", room_type=RoomType.LIVE)
    target_room = Room(name="306", room_type=RoomType.LIVE)
    session.add_all([broadband, department, old_room, target_room])
    session.flush()
    session.add(
        Assignment(
            broadband_id=broadband.id,
            room_id=old_room.id,
            department_id=department.id,
            line_role="primary",
            starts_at=datetime(2026, 7, 19, 15, 0),
        )
    )
    session.commit()

    transfer_page = authenticated_client.get(f"/broadbands/{broadband.id}/transfer")
    assert 'value="2026-07-20T00:00"' in transfer_page.text
    response = authenticated_client.post(
        f"/broadbands/{broadband.id}/transfer",
        data={
            "csrf_token": _csrf(authenticated_client, f"/broadbands/{broadband.id}/transfer"),
            "target_room_id": target_room.id,
            "target_department_id": department.id,
            "line_role": "primary",
            "occurred_at": "2026-07-20T00:30",
            "reason": "scheduled midnight move",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    assignments = list(
        session.scalars(select(Assignment).where(Assignment.broadband_id == broadband.id).order_by(Assignment.starts_at))
    )
    assert assignments[1].starts_at.hour == 16
    assert assignments[1].starts_at.minute == 30

    timeline = authenticated_client.get(f"/api/broadbands/{broadband.id}/timeline")
    timeline_fragment = authenticated_client.get(
        f"/api/broadbands/{broadband.id}/timeline", headers={"HX-Request": "true"}
    )
    current_export = authenticated_client.get("/reports/assignments.csv")
    deactivation = authenticated_client.post(
        f"/broadbands/{broadband.id}/deactivate",
        data={"csrf_token": _csrf(authenticated_client, "/broadbands")},
        follow_redirects=False,
    )

    assert timeline.status_code == 200
    assert timeline.json()["current_room"] == "305"
    assert timeline.json()["segments"][0]["starts_at"] == "2026-07-19T23:00:00+08:00"
    assert "2026-07-19T23:00:00+08:00" in timeline_fragment.text
    assert current_export.status_code == 200
    assert ",305," in current_export.text
    assert ",306," not in current_export.text
    assert deactivation.status_code == 409


def test_backup_scheduler_runs_the_entrypoint_through_posix_sh() -> None:
    backup_script = Path("deploy/backup.sh").read_text(encoding="utf-8")
    runbook = Path("deploy/README.md").read_text(encoding="utf-8")

    assert backup_script.startswith("#!/bin/sh\n")
    assert "sh ./deploy/backup.sh" in runbook
    assert "sh /vol1/1000/app_data/broadband-asset-register/deploy/backup.sh" in runbook


def test_backup_script_is_forced_to_lf_for_posix_sh_on_the_nas() -> None:
    attributes_path = Path(".gitattributes")

    assert attributes_path.is_file()
    assert "deploy/backup.sh text eol=lf" in attributes_path.read_text(encoding="utf-8")
