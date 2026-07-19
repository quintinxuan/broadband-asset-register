from datetime import datetime

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models import allocation, attachment, audit, broadband, catalog  # noqa: F401
from app.models.allocation import Assignment
from app.models.base import Base
from app.models.broadband import Broadband
from app.models.catalog import Department, Room, RoomType
from app.services.allocation import AllocationConflict, PrimaryLineConflict, create_assignment


def dt(day: int) -> datetime:
    return datetime(2026, 7, day)


@pytest.fixture
def session() -> Session:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as database_session:
        yield database_session


@pytest.fixture
def inventory(session: Session) -> tuple[Broadband, Department, Room, Room]:
    broadband = Broadband(asset_code="BB-001")
    department = Department(name="Operations")
    live_room = Room(name="Live 306", room_type=RoomType.LIVE)
    normal_room = Room(name="Office 307", room_type=RoomType.NORMAL)
    session.add_all([broadband, department, live_room, normal_room])
    session.commit()
    return broadband, department, live_room, normal_room


def test_same_broadband_cannot_have_overlapping_assignments(
    session: Session, inventory: tuple[Broadband, Department, Room, Room]
) -> None:
    broadband, department, live_room, _ = inventory
    create_assignment(session, broadband.id, live_room.id, department.id, "primary", dt(1), None)
    session.commit()

    with pytest.raises(AllocationConflict):
        create_assignment(session, broadband.id, live_room.id, department.id, "backup", dt(2), None)

    assert len(list(session.scalars(select(Assignment)))) == 1


def test_live_room_rejects_second_active_primary_without_creating_row(
    session: Session, inventory: tuple[Broadband, Department, Room, Room]
) -> None:
    first, department, live_room, _ = inventory
    second = Broadband(asset_code="BB-002")
    session.add(second)
    session.commit()
    create_assignment(session, first.id, live_room.id, department.id, "primary", dt(1), None)
    session.commit()

    with pytest.raises(PrimaryLineConflict):
        create_assignment(session, second.id, live_room.id, department.id, "primary", dt(2), None)

    assert len(list(session.scalars(select(Assignment)))) == 1


def test_live_room_allows_any_number_of_backup_lines(
    session: Session, inventory: tuple[Broadband, Department, Room, Room]
) -> None:
    first, department, live_room, _ = inventory
    second = Broadband(asset_code="BB-002")
    session.add(second)
    session.commit()

    create_assignment(session, first.id, live_room.id, department.id, "backup", dt(1), None)
    create_assignment(session, second.id, live_room.id, department.id, "backup", dt(1), None)
    session.commit()

    assert len(list(session.scalars(select(Assignment)))) == 2


def test_normal_room_allows_multiple_primary_lines(
    session: Session, inventory: tuple[Broadband, Department, Room, Room]
) -> None:
    first, department, _, normal_room = inventory
    second = Broadband(asset_code="BB-002")
    session.add(second)
    session.commit()

    create_assignment(session, first.id, normal_room.id, department.id, "primary", dt(1), None)
    create_assignment(session, second.id, normal_room.id, department.id, "primary", dt(1), None)
    session.commit()

    assert len(list(session.scalars(select(Assignment)))) == 2
