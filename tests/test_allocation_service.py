from datetime import datetime

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import OperationalError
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


def test_assignment_rejects_missing_department_without_creating_row(
    session: Session, inventory: tuple[Broadband, Department, Room, Room]
) -> None:
    broadband, _, live_room, _ = inventory

    with pytest.raises(ValueError, match="target department does not exist"):
        create_assignment(session, broadband.id, live_room.id, "missing-department", "primary", dt(1), None)

    assert len(list(session.scalars(select(Assignment)))) == 0


def test_assignment_rejects_inactive_department_without_creating_row(
    session: Session, inventory: tuple[Broadband, Department, Room, Room]
) -> None:
    broadband, department, live_room, _ = inventory
    department.is_active = False
    session.commit()

    with pytest.raises(ValueError, match="target department is inactive"):
        create_assignment(session, broadband.id, live_room.id, department.id, "primary", dt(1), None)

    assert len(list(session.scalars(select(Assignment)))) == 0


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("broadband", "missing", "target broadband does not exist"),
        ("broadband", "inactive", "target broadband is inactive"),
        ("room", "missing", "target room does not exist"),
        ("room", "inactive", "target room is inactive"),
    ],
)
def test_assignment_requires_existing_active_broadband_and_room(
    session: Session,
    inventory: tuple[Broadband, Department, Room, Room],
    field: str,
    value: str,
    message: str,
) -> None:
    broadband, department, live_room, _ = inventory
    broadband_id, room_id = broadband.id, live_room.id
    if field == "broadband" and value == "missing":
        broadband_id = "missing-broadband"
    elif field == "broadband":
        broadband.is_active = False
        session.commit()
    elif value == "missing":
        room_id = "missing-room"
    else:
        live_room.is_active = False
        session.commit()

    with pytest.raises(ValueError, match=message):
        create_assignment(session, broadband_id, room_id, department.id, "primary", dt(1), None)

    assert len(list(session.scalars(select(Assignment)))) == 0


def test_assignment_rejects_unrelated_open_sqlite_write_transaction(
    session: Session, inventory: tuple[Broadband, Department, Room, Room]
) -> None:
    broadband, department, live_room, _ = inventory
    session.add(Broadband(asset_code="BB-002"))
    session.flush()

    with pytest.raises(RuntimeError, match="Allocation writes require a clean SQLite transaction"):
        create_assignment(session, broadband.id, live_room.id, department.id, "primary", dt(1), None)

    assert len(list(session.scalars(select(Assignment)))) == 0
    session.rollback()


def test_sqlite_assignment_write_starts_immediate_transaction(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'allocation.db'}", connect_args={"timeout": 0.05})
    Base.metadata.create_all(engine)
    statements: list[str] = []

    def capture_statement(*args: object) -> None:
        statements.append(str(args[2]).strip().upper())

    event.listen(engine, "before_cursor_execute", capture_statement)
    with Session(engine) as setup:
        broadband = Broadband(asset_code="BB-001")
        second_broadband = Broadband(asset_code="BB-002")
        department = Department(name="Operations")
        room = Room(name="Live 306", room_type=RoomType.LIVE)
        setup.add_all([broadband, second_broadband, department, room])
        setup.commit()
        broadband_id, second_broadband_id = broadband.id, second_broadband.id
        department_id, room_id = department.id, room.id

    first_writer = Session(engine)
    try:
        create_assignment(first_writer, broadband_id, room_id, department_id, "primary", dt(1), None)

        assert "BEGIN IMMEDIATE" in statements
        with Session(engine) as second_writer:
            with pytest.raises(OperationalError, match="database is locked"):
                second_writer.connection().exec_driver_sql("BEGIN IMMEDIATE")
        first_writer.commit()
        first_writer.get(Broadband, broadband_id)
        statements.clear()
        create_assignment(first_writer, second_broadband_id, room_id, department_id, "backup", dt(1), None)
        assert "BEGIN IMMEDIATE" in statements
    finally:
        first_writer.rollback()
        first_writer.close()
        event.remove(engine, "before_cursor_execute", capture_statement)
