from datetime import datetime

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models import allocation, attachment, audit, broadband, catalog  # noqa: F401
from app.models.allocation import Assignment, Transfer
from app.models.audit import AuditEvent
from app.models.base import Base
from app.models.broadband import Broadband
from app.models.catalog import Department, Room, RoomType
from app.services.allocation import PrimaryLineConflict, transfer_broadband


def dt(day: int) -> datetime:
    return datetime(2026, 7, day)


@pytest.fixture
def session() -> Session:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as database_session:
        yield database_session


@pytest.fixture
def seeded_assignment(session: Session) -> tuple[Assignment, Department, Room]:
    broadband = Broadband(asset_code="BB-001")
    department = Department(name="Operations")
    old_room = Room(name="Live 305", room_type=RoomType.LIVE)
    session.add_all([broadband, department, old_room])
    session.flush()
    assignment = Assignment(
        broadband_id=broadband.id,
        room_id=old_room.id,
        department_id=department.id,
        line_role="primary",
        starts_at=dt(1),
    )
    session.add(assignment)
    session.commit()
    return assignment, department, old_room


def test_transfer_closes_old_assignment_and_creates_history(
    session: Session, seeded_assignment: tuple[Assignment, Department, Room]
) -> None:
    old_assignment, department, _ = seeded_assignment
    target_room = Room(name="Live 306", room_type=RoomType.LIVE)
    session.add(target_room)
    session.commit()

    transfer = transfer_broadband(
        session,
        old_assignment.broadband_id,
        target_room.id,
        department.id,
        "backup",
        dt(19),
        "network issue",
        "admin-1",
    )
    session.commit()

    assert transfer.old_assignment.ends_at == dt(19)
    assert transfer.new_assignment.room_id == target_room.id
    assert session.scalar(select(AuditEvent).where(AuditEvent.action == "broadband.transfer")) is not None


def test_conflicting_transfer_rolls_back_all_rows(
    session: Session, seeded_assignment: tuple[Assignment, Department, Room]
) -> None:
    old_assignment, department, _ = seeded_assignment
    target_room = Room(name="Live 306", room_type=RoomType.LIVE)
    other_broadband = Broadband(asset_code="BB-002")
    session.add_all([target_room, other_broadband])
    session.flush()
    session.add(
        Assignment(
            broadband_id=other_broadband.id,
            room_id=target_room.id,
            department_id=department.id,
            line_role="primary",
            starts_at=dt(1),
        )
    )
    session.commit()

    with pytest.raises(PrimaryLineConflict):
        transfer_broadband(
            session,
            old_assignment.broadband_id,
            target_room.id,
            department.id,
            "primary",
            dt(19),
            "network issue",
            "admin-1",
        )

    session.refresh(old_assignment)
    assert old_assignment.ends_at is None
    assert len(list(session.scalars(select(Transfer)))) == 0
    assert len(list(session.scalars(select(AuditEvent).where(AuditEvent.action == "broadband.transfer")))) == 0


def test_transfer_rolls_back_after_audit_failure(
    session: Session, seeded_assignment: tuple[Assignment, Department, Room], monkeypatch: pytest.MonkeyPatch
) -> None:
    old_assignment, department, _ = seeded_assignment
    target_room = Room(name="Live 306", room_type=RoomType.LIVE)
    session.add(target_room)
    session.commit()

    def fail_audit(*args: object, **kwargs: object) -> None:
        raise RuntimeError("audit unavailable")

    monkeypatch.setattr("app.services.allocation.record_audit", fail_audit)
    with pytest.raises(RuntimeError, match="audit unavailable"):
        transfer_broadband(
            session,
            old_assignment.broadband_id,
            target_room.id,
            department.id,
            "backup",
            dt(19),
            "network issue",
            "admin-1",
        )

    session.refresh(old_assignment)
    assert old_assignment.ends_at is None
    assert len(list(session.scalars(select(Transfer)))) == 0
    assert len(list(session.scalars(select(AuditEvent)))) == 0
