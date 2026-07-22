from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
from typing import Iterator

from sqlalchemy import or_, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.models.allocation import Assignment, LineRole, Transfer
from app.models.broadband import Broadband
from app.models.catalog import Department, Room, RoomType
from app.services.audit import record_audit
from app.services.operational_time import assignment_effective_at, normalize_utc


class AllocationConflict(Exception):
    """Raised when a broadband would have overlapping assignment history."""


class PrimaryLineConflict(Exception):
    """Raised when a live room would have more than one active primary line."""


class AllocationTransactionError(RuntimeError):
    """Raised when SQLite cannot safely acquire the allocation write lock."""


@contextmanager
def _transaction(session: Session) -> Iterator[None]:
    """Use the caller's transaction without allowing an unsafe SQLite write upgrade."""
    current_transaction = session.get_transaction()
    if session.get_bind().dialect.name == "sqlite" and (
        "allocation_immediate_transaction" not in session.info
        or session.info["allocation_immediate_transaction"] is not current_transaction
    ):
        try:
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        except OperationalError as error:
            if "cannot start a transaction within a transaction" in str(error).lower():
                raise AllocationTransactionError(
                    "Allocation writes require a clean SQLite transaction; commit or rollback unrelated writes first"
                ) from error
            raise
        session.info["allocation_immediate_transaction"] = session.get_transaction()
    transaction = session.begin_nested() if session.in_transaction() else session.begin()
    with transaction:
        yield


def _overlap_conditions(starts_at: datetime, ends_at: datetime | None) -> list[object]:
    starts_at = normalize_utc(starts_at)
    ends_at = normalize_utc(ends_at) if ends_at is not None else None
    conditions: list[object] = [or_(Assignment.ends_at.is_(None), Assignment.ends_at > starts_at)]
    if ends_at is not None:
        conditions.append(Assignment.starts_at < ends_at)
    return conditions


def _conflicting_assignments(
    session: Session,
    broadband_id: str,
    starts_at: datetime,
    ends_at: datetime | None,
    excluded_assignment_id: str | None = None,
) -> list[Assignment]:
    statement = select(Assignment).where(Assignment.broadband_id == broadband_id, *_overlap_conditions(starts_at, ends_at))
    if excluded_assignment_id is not None:
        statement = statement.where(Assignment.id != excluded_assignment_id)
    return list(session.scalars(statement))


def _primary_conflicts(
    session: Session,
    room: Room,
    starts_at: datetime,
    ends_at: datetime | None,
    excluded_assignment_id: str | None = None,
) -> list[Assignment]:
    if room.room_type is not RoomType.LIVE:
        return []
    statement = select(Assignment).where(
        Assignment.room_id == room.id,
        Assignment.line_role == LineRole.PRIMARY,
        *_overlap_conditions(starts_at, ends_at),
    )
    if excluded_assignment_id is not None:
        statement = statement.where(Assignment.id != excluded_assignment_id)
    return list(session.scalars(statement))


def _line_role(line_role: LineRole | str) -> LineRole:
    try:
        return LineRole(line_role)
    except ValueError as error:
        raise ValueError("line_role must be primary or backup") from error


def _validate_assignment(
    session: Session,
    broadband_id: str,
    room_id: str,
    department_id: str,
    line_role: LineRole,
    starts_at: datetime,
    ends_at: datetime | None,
    excluded_assignment_id: str | None = None,
) -> None:
    if ends_at is not None and ends_at <= starts_at:
        raise ValueError("ends_at must be later than starts_at")
    broadband = session.get(Broadband, broadband_id)
    if broadband is None:
        raise ValueError("target broadband does not exist")
    if not broadband.is_active:
        raise ValueError("target broadband is inactive")
    room = session.get(Room, room_id)
    if room is None:
        raise ValueError("target room does not exist")
    if not room.is_active:
        raise ValueError("target room is inactive")
    department = session.get(Department, department_id)
    if department is None:
        raise ValueError("target department does not exist")
    if not department.is_active:
        raise ValueError("target department is inactive")
    if _conflicting_assignments(session, broadband_id, starts_at, ends_at, excluded_assignment_id):
        raise AllocationConflict("broadband already has an overlapping assignment")
    if line_role is LineRole.PRIMARY and _primary_conflicts(
        session, room, starts_at, ends_at, excluded_assignment_id
    ):
        raise PrimaryLineConflict("live room already has an active primary line")


def create_assignment(
    session: Session,
    broadband_id: str,
    room_id: str,
    department_id: str,
    line_role: LineRole | str,
    starts_at: datetime,
    ends_at: datetime | None,
) -> Assignment:
    """Create immutable history; SQLite callers must commit unrelated writes first."""
    resolved_role = _line_role(line_role)
    starts_at = normalize_utc(starts_at)
    ends_at = normalize_utc(ends_at) if ends_at is not None else None
    with _transaction(session):
        _validate_assignment(session, broadband_id, room_id, department_id, resolved_role, starts_at, ends_at)
        assignment = Assignment(
            broadband_id=broadband_id,
            room_id=room_id,
            department_id=department_id,
            line_role=resolved_role,
            starts_at=starts_at,
            ends_at=ends_at,
        )
        session.add(assignment)
        session.flush()
    return assignment


def transfer_broadband(
    session: Session,
    broadband_id: str,
    target_room_id: str,
    target_department_id: str,
    line_role: LineRole | str,
    occurred_at: datetime,
    reason: str,
    actor_id: str,
) -> Transfer:
    """Atomically transfer history; SQLite callers must commit unrelated writes first."""
    resolved_role = _line_role(line_role)
    occurred_at = normalize_utc(occurred_at)
    with _transaction(session):
        active_assignments = list(
            session.scalars(
                select(Assignment).where(
                    Assignment.broadband_id == broadband_id,
                    *assignment_effective_at(occurred_at),
                )
            )
        )
        if len(active_assignments) > 1:
            raise AllocationConflict("broadband has overlapping active assignments")
        old_assignment = active_assignments[0] if active_assignments else None
        excluded_assignment_id = old_assignment.id if old_assignment is not None else None
        _validate_assignment(
            session,
            broadband_id,
            target_room_id,
            target_department_id,
            resolved_role,
            occurred_at,
            None,
            excluded_assignment_id,
        )
        if old_assignment is not None:
            old_assignment.ends_at = occurred_at
        new_assignment = Assignment(
            broadband_id=broadband_id,
            room_id=target_room_id,
            department_id=target_department_id,
            line_role=resolved_role,
            starts_at=occurred_at,
        )
        session.add(new_assignment)
        session.flush()
        transfer = Transfer(
            old_assignment_id=old_assignment.id if old_assignment is not None else None,
            new_assignment_id=new_assignment.id,
            reason=reason.strip(),
            occurred_at=occurred_at,
            operator_id=actor_id,
        )
        session.add(transfer)
        session.flush()
        record_audit(
            session,
            "broadband.transfer",
            "broadband",
            broadband_id,
            actor_id,
            {
                "old_assignment_id": old_assignment.id if old_assignment is not None else None,
                "new_assignment_id": new_assignment.id,
                "transfer_id": transfer.id,
                "target_room_id": target_room_id,
            },
        )
        session.flush()
    return transfer
