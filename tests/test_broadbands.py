import re
from pathlib import Path
from uuid import uuid4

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
from app.models.admin import Admin
from app.models.allocation import Assignment
from app.models.audit import AuditEvent
from app.models.base import Base
from app.models.broadband import Broadband
from app.models.catalog import Department, Room, RoomType
from app.services.auth import create_admin
from app.services.crypto import encrypt_secret


@pytest.fixture
def session() -> Session:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as database_session:
        yield database_session


@pytest.fixture
def authenticated_client(session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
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


def csrf_token(client: TestClient, path: str) -> str:
    response = client.get(path)
    assert response.status_code == 200
    match = re.search(r'name="csrf_token" value="([^"]+)"', response.text)
    assert match is not None
    return match.group(1)


@pytest.fixture
def broadband(session: Session) -> Broadband:
    item = Broadband(asset_code="BB-001", account="account-1", encrypted_password="opaque-token")
    session.add(item)
    session.commit()
    return item


@pytest.fixture
def broadband_with_assignment(session: Session, broadband: Broadband) -> Broadband:
    from datetime import datetime, timedelta, timezone

    department = Department(name="Operations")
    room = Room(name="306", room_type=RoomType.LIVE)
    session.add_all([department, room])
    session.flush()
    session.add(
        Assignment(
            broadband_id=broadband.id,
            room_id=room.id,
            department_id=department.id,
            line_role="primary",
            starts_at=datetime.now(timezone.utc) - timedelta(days=3),
            ends_at=datetime.now(timezone.utc) - timedelta(days=2),
        )
    )
    session.commit()
    return broadband


def test_broadband_list_masks_password(authenticated_client: TestClient, broadband: Broadband) -> None:
    response = authenticated_client.get("/broadbands")

    assert response.status_code == 200
    assert "opaque-token" not in response.text
    assert "••••••••" in response.text


def test_broadband_list_searches_safe_active_fields(authenticated_client: TestClient, session: Session) -> None:
    assets = [
        Broadband(asset_code="BB-Asset-Term", encrypted_password="never-render"),
        Broadband(asset_code="BB-Carrier", carrier="Shared Carrier"),
        Broadband(asset_code="BB-Account", account="operator-account"),
        Broadband(asset_code="BB-Bound-Name", bound_name="Search Owner"),
        Broadband(asset_code="BB-Bound-Phone", bound_phone="13800000000"),
    ]
    inactive = Broadband(asset_code="BB-Inactive", carrier="Shared Carrier", is_active=False)
    session.add_all([*assets, inactive])
    session.commit()

    for query, expected_asset_code in (
        ("asset-term", "BB-Asset-Term"),
        ("shared carrier", "BB-Carrier"),
        ("operator-account", "BB-Account"),
        ("search owner", "BB-Bound-Name"),
        ("13800000000", "BB-Bound-Phone"),
    ):
        response = authenticated_client.get(f"/broadbands?q={query.replace(' ', '+')}")

        assert response.status_code == 200
        assert expected_asset_code in response.text
        assert "never-render" not in response.text

    carrier_search = authenticated_client.get("/broadbands?q=shared+carrier")

    assert "BB-Carrier" in carrier_search.text
    assert "BB-Inactive" not in carrier_search.text
    assert 'value="search owner"' in authenticated_client.get("/broadbands?q=search+owner").text


def test_broadband_list_search_empty_state_and_whitespace_query(authenticated_client: TestClient, session: Session) -> None:
    session.add(Broadband(asset_code="BB-Whitespace", carrier="Carrier"))
    session.commit()

    no_match = authenticated_client.get("/broadbands?q=not-found")
    all_active = authenticated_client.get("/broadbands?q=+++ ")

    assert no_match.status_code == 200
    assert "No matching active broadband" in no_match.text
    assert all_active.status_code == 200
    assert "BB-Whitespace" in all_active.text


def test_broadband_list_search_treats_like_wildcards_literally_and_keeps_credentials_out_of_http(
    authenticated_client: TestClient, session: Session
) -> None:
    sensitive_values = (
        "credential-percent-must-not-render",
        "credential-underscore-must-not-render",
        "ACCOUNT-SHOULD-NOT-RENDER",
        "BOUND-NAME-SHOULD-NOT-RENDER",
        "13900000000",
    )
    session.add_all([
        Broadband(
            asset_code="BB-LITERAL-%",
            account=sensitive_values[2],
            encrypted_password=sensitive_values[0],
        ),
        Broadband(
            asset_code="BB-LITERAL-_",
            bound_name=sensitive_values[3],
            bound_phone=sensitive_values[4],
            encrypted_password=sensitive_values[1],
        ),
        Broadband(asset_code="BB-PLAIN", carrier="ordinary carrier"),
    ])
    session.commit()

    percent_response = authenticated_client.get("/broadbands", params={"q": "%"})
    underscore_response = authenticated_client.get("/broadbands", params={"q": "_"})

    assert percent_response.status_code == 200
    assert "BB-LITERAL-%" in percent_response.text
    assert "BB-LITERAL-_" not in percent_response.text
    assert "BB-PLAIN" not in percent_response.text
    assert underscore_response.status_code == 200
    assert "BB-LITERAL-_" in underscore_response.text
    assert "BB-LITERAL-%" not in underscore_response.text
    assert "BB-PLAIN" not in underscore_response.text
    for value in sensitive_values:
        assert value not in percent_response.text
        assert value not in underscore_response.text


def test_broadband_list_search_does_not_match_notes_or_credentials(
    authenticated_client: TestClient, session: Session
) -> None:
    session.add(
        Broadband(
            asset_code="BB-HIDDEN-FIELDS",
            note="note-only-search-token",
            encrypted_password="credential-only-search-token",
        )
    )
    session.commit()

    note_response = authenticated_client.get("/broadbands", params={"q": "note-only-search-token"})
    credential_response = authenticated_client.get("/broadbands", params={"q": "credential-only-search-token"})

    assert "BB-HIDDEN-FIELDS" not in note_response.text
    assert "BB-HIDDEN-FIELDS" not in credential_response.text


def test_deactivate_keeps_history(
    authenticated_client: TestClient, session: Session, broadband_with_assignment: Broadband
) -> None:
    response = authenticated_client.post(
        f"/broadbands/{broadband_with_assignment.id}/deactivate",
        data={"csrf_token": csrf_token(authenticated_client, "/broadbands")},
        follow_redirects=False,
    )

    assert response.status_code == 303
    session.refresh(broadband_with_assignment)
    assert broadband_with_assignment.is_active is False
    assert session.scalar(select(Assignment).where(Assignment.broadband_id == broadband_with_assignment.id)) is not None
    assert session.scalar(
        select(AuditEvent).where(
            AuditEvent.action == "broadband.deactivate", AuditEvent.entity_id == broadband_with_assignment.id
        )
    ) is not None


def test_deactivate_rejects_broadband_with_effective_assignment(
    authenticated_client: TestClient, session: Session, broadband: Broadband
) -> None:
    from datetime import datetime, timedelta, timezone

    department = Department(name="Operations")
    room = Room(name="306", room_type=RoomType.LIVE)
    session.add_all([department, room])
    session.flush()
    assignment = Assignment(
        broadband_id=broadband.id,
        room_id=room.id,
        department_id=department.id,
        line_role="primary",
        starts_at=datetime.now(timezone.utc) - timedelta(minutes=1),
    )
    session.add(assignment)
    session.commit()

    response = authenticated_client.post(
        f"/broadbands/{broadband.id}/deactivate",
        data={"csrf_token": csrf_token(authenticated_client, "/broadbands")},
        follow_redirects=False,
    )

    assert response.status_code == 409
    session.refresh(broadband)
    assert broadband.is_active is True
    assert session.get(Assignment, assignment.id) is not None
    assert session.scalar(
        select(AuditEvent).where(
            AuditEvent.action == "broadband.deactivate", AuditEvent.entity_id == broadband.id
        )
    ) is None


def test_broadband_create_requires_csrf(authenticated_client: TestClient) -> None:
    response = authenticated_client.post("/broadbands", data={"asset_code": "BB-002"})

    assert response.status_code == 403


def test_broadband_create_stores_image_under_opaque_name(
    authenticated_client: TestClient, session: Session, tmp_path: Path
) -> None:
    response = authenticated_client.post(
        "/broadbands",
        data={
            "csrf_token": csrf_token(authenticated_client, "/broadbands/new"),
            "asset_code": "BB-002",
            "account": "account-2",
            "carrier": "carrier",
            "password": "",
            "monthly_fee_cents": "10000",
            "bound_name": "",
            "bound_phone": "",
            "note": "",
        },
        files={"attachment": ("proof.png", b"\x89PNG\r\n\x1a\n", "image/png")},
        follow_redirects=False,
    )

    assert response.status_code == 303
    created = session.scalar(select(Broadband).where(Broadband.asset_code == "BB-002"))
    assert created is not None
    attachment = created.attachments[0]
    assert attachment.display_name == "proof.png"
    assert attachment.stored_filename != attachment.display_name
    assert (tmp_path / "uploads" / attachment.stored_filename).is_file()
    assert session.scalar(
        select(AuditEvent).where(AuditEvent.action == "broadband.create", AuditEvent.entity_id == created.id)
    ) is not None
    assert session.scalar(
        select(AuditEvent).where(AuditEvent.action == "broadband.attachment", AuditEvent.entity_id == created.id)
    ) is not None


def test_room_create_requires_csrf_and_audits(authenticated_client: TestClient, session: Session) -> None:
    rejected = authenticated_client.post("/rooms", data={"name": "307", "room_type": "live"})
    accepted = authenticated_client.post(
        "/rooms",
        data={"csrf_token": csrf_token(authenticated_client, "/rooms"), "name": "307", "room_type": "live"},
        follow_redirects=False,
    )

    assert rejected.status_code == 403
    assert accepted.status_code == 303
    room = session.scalar(select(Room).where(Room.name == "307"))
    assert room is not None
    assert room.room_type is RoomType.LIVE
    assert session.scalar(
        select(AuditEvent).where(AuditEvent.action == "room.create", AuditEvent.entity_id == room.id)
    ) is not None


def test_department_management_is_authenticated_csrf_protected_and_audited(
    authenticated_client: TestClient, session: Session
) -> None:
    page = authenticated_client.get("/departments")
    rejected = authenticated_client.post("/departments", data={"name": "Operations"})
    accepted = authenticated_client.post(
        "/departments",
        data={"csrf_token": csrf_token(authenticated_client, "/departments"), "name": "Operations"},
        follow_redirects=False,
    )

    assert page.status_code == 200
    assert 'action="/departments"' in page.text
    assert rejected.status_code == 403
    assert accepted.status_code == 303
    department = session.scalar(select(Department).where(Department.name == "Operations"))
    assert department is not None
    assert session.scalar(
        select(AuditEvent).where(AuditEvent.action == "department.create", AuditEvent.entity_id == department.id)
    ) is not None


def test_broadband_list_exposes_safe_management_links(authenticated_client: TestClient, broadband: Broadband) -> None:
    response = authenticated_client.get("/broadbands")

    assert response.status_code == 200
    assert f'href="/broadbands/{broadband.id}/transfer"' in response.text
    assert f'action="/broadbands/{broadband.id}/reveal"' in response.text
    assert f'href="/broadbands/{broadband.id}/edit"' in response.text
    assert "opaque-token" not in response.text


def test_broadband_edit_records_audit(
    authenticated_client: TestClient, session: Session, broadband: Broadband
) -> None:
    response = authenticated_client.post(
        f"/broadbands/{broadband.id}/edit",
        data={
            "csrf_token": csrf_token(authenticated_client, f"/broadbands/{broadband.id}/edit"),
            "asset_code": broadband.asset_code,
            "account": broadband.account,
            "carrier": "updated-carrier",
            "password": "",
            "monthly_fee_cents": "",
            "bound_name": "",
            "bound_phone": "",
            "note": "",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    session.refresh(broadband)
    assert broadband.carrier == "updated-carrier"
    assert session.scalar(
        select(AuditEvent).where(AuditEvent.action == "broadband.edit", AuditEvent.entity_id == broadband.id)
    ) is not None


def test_broadband_reveal_is_audited(
    authenticated_client: TestClient, session: Session, broadband: Broadband
) -> None:
    broadband.encrypted_password = encrypt_secret(uuid4().hex, get_settings().password_encryption_key)
    session.commit()

    response = authenticated_client.post(
        f"/broadbands/{broadband.id}/reveal",
        data={"csrf_token": csrf_token(authenticated_client, "/broadbands")},
    )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert session.scalar(
        select(AuditEvent).where(AuditEvent.action == "broadband.reveal", AuditEvent.entity_id == broadband.id)
    ) is not None


def test_failed_edit_with_attachment_removes_the_uploaded_file(
    authenticated_client: TestClient, session: Session, broadband: Broadband, tmp_path: Path
) -> None:
    session.add(Broadband(asset_code="BB-002"))
    session.commit()

    response = authenticated_client.post(
        f"/broadbands/{broadband.id}/edit",
        data={
            "csrf_token": csrf_token(authenticated_client, f"/broadbands/{broadband.id}/edit"),
            "asset_code": "BB-002",
            "account": "",
            "carrier": "",
            "password": "",
            "monthly_fee_cents": "",
            "bound_name": "",
            "bound_phone": "",
            "note": "",
        },
        files={"attachment": ("proof.png", b"\x89PNG\r\n\x1a\n", "image/png")},
        follow_redirects=False,
    )

    assert response.status_code == 409
    uploads_dir = tmp_path / "uploads"
    assert not uploads_dir.exists() or not list(uploads_dir.iterdir())


def test_invalid_monthly_fee_returns_a_client_error(authenticated_client: TestClient) -> None:
    response = authenticated_client.post(
        "/broadbands",
        data={
            "csrf_token": csrf_token(authenticated_client, "/broadbands/new"),
            "asset_code": "BB-002",
            "monthly_fee_cents": "not-a-number",
        },
        follow_redirects=False,
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Monthly fee must be a whole number of cents"
