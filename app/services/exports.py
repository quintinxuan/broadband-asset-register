"""Password-safe report exports built from explicit column selections."""

import csv
from collections.abc import Iterable, Sequence
from datetime import datetime
from io import BytesIO, StringIO

from openpyxl import Workbook
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, aliased

from app.models.allocation import Assignment, Transfer
from app.models.broadband import Broadband
from app.models.catalog import Department, Room


def _csv_bytes(headers: Sequence[str], rows: Iterable[Sequence[object]]) -> bytes:
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(_spreadsheet_safe_row(headers))
    writer.writerows(_spreadsheet_safe_row(row) for row in rows)
    return output.getvalue().encode("utf-8")


def _xlsx_bytes(headers: Sequence[str], rows: Iterable[Sequence[object]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(_spreadsheet_safe_row(headers))
    for row in rows:
        sheet.append(_spreadsheet_safe_row(row))
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _spreadsheet_safe_row(row: Sequence[object]) -> list[object]:
    return [
        f"'{value}" if isinstance(value, str) and value.startswith(("=", "+", "-", "@")) else value
        for value in row
    ]


def _assignment_effective_at(now: datetime) -> list[object]:
    return [
        Assignment.starts_at <= now,
        or_(Assignment.ends_at.is_(None), Assignment.ends_at > now),
    ]


def _assignment_rows(session: Session, now: datetime | None = None) -> list[tuple[object, ...]]:
    effective_now = now or datetime.now()
    statement = (
        select(
            Broadband.asset_code,
            Broadband.account,
            Broadband.carrier,
            Broadband.bound_name,
            Broadband.bound_phone,
            Room.name,
            Department.name,
            Assignment.line_role,
            Assignment.starts_at,
        )
        .join(Assignment, Assignment.broadband_id == Broadband.id)
        .join(Room, Room.id == Assignment.room_id)
        .join(Department, Department.id == Assignment.department_id)
        .where(*_assignment_effective_at(effective_now))
        .order_by(Broadband.asset_code)
    )
    return [tuple(row) for row in session.execute(statement)]


def _transfer_rows(session: Session) -> list[tuple[object, ...]]:
    old_assignment = aliased(Assignment)
    new_assignment = aliased(Assignment)
    old_room = aliased(Room)
    new_room = aliased(Room)
    statement = (
        select(
            Transfer.occurred_at,
            Broadband.asset_code,
            old_room.name,
            new_room.name,
            Department.name,
            new_assignment.line_role,
            Transfer.reason,
            Transfer.operator_id,
        )
        .join(new_assignment, Transfer.new_assignment_id == new_assignment.id)
        .join(Broadband, Broadband.id == new_assignment.broadband_id)
        .join(new_room, new_room.id == new_assignment.room_id)
        .join(Department, Department.id == new_assignment.department_id)
        .outerjoin(old_assignment, Transfer.old_assignment_id == old_assignment.id)
        .outerjoin(old_room, old_room.id == old_assignment.room_id)
        .order_by(Transfer.occurred_at.desc())
    )
    return [tuple(row) for row in session.execute(statement)]


def _monthly_fee_rows(session: Session) -> list[tuple[object, ...]]:
    statement = select(
        Broadband.asset_code,
        Broadband.account,
        Broadband.carrier,
        Broadband.bound_name,
        Broadband.bound_phone,
        Broadband.monthly_fee_cents,
    ).order_by(Broadband.asset_code)
    return [tuple(row) for row in session.execute(statement)]


ASSIGNMENT_HEADERS = (
    "Asset code",
    "Account",
    "Carrier",
    "Bound name",
    "Bound phone",
    "Current room",
    "Department",
    "Line role",
    "Started at",
)
TRANSFER_HEADERS = (
    "Occurred at",
    "Asset code",
    "Previous room",
    "New room",
    "Department",
    "Line role",
    "Reason",
    "Operator",
)
MONTHLY_FEE_HEADERS = ("Asset code", "Account", "Carrier", "Bound name", "Bound phone", "Monthly fee cents")


def export_assignments_csv(session: Session, now: datetime | None = None) -> bytes:
    return _csv_bytes(ASSIGNMENT_HEADERS, _assignment_rows(session, now))


def export_assignments_xlsx(session: Session, now: datetime | None = None) -> bytes:
    return _xlsx_bytes(ASSIGNMENT_HEADERS, _assignment_rows(session, now))


def export_transfers_csv(session: Session) -> bytes:
    return _csv_bytes(TRANSFER_HEADERS, _transfer_rows(session))


def export_transfers_xlsx(session: Session) -> bytes:
    return _xlsx_bytes(TRANSFER_HEADERS, _transfer_rows(session))


def export_monthly_fees_csv(session: Session) -> bytes:
    return _csv_bytes(MONTHLY_FEE_HEADERS, _monthly_fee_rows(session))


def export_monthly_fees_xlsx(session: Session) -> bytes:
    return _xlsx_bytes(MONTHLY_FEE_HEADERS, _monthly_fee_rows(session))
