import csv
from datetime import datetime
from io import BytesIO, StringIO

from openpyxl import load_workbook
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import allocation, attachment, audit, broadband, catalog  # noqa: F401
from app.models.allocation import Assignment, Transfer
from app.models.base import Base
from app.models.broadband import Broadband
from app.models.catalog import Department, Room, RoomType
from app.services.exports import (
    export_assignments_csv,
    export_assignments_xlsx,
    export_monthly_fees_csv,
    export_monthly_fees_xlsx,
    export_transfers_csv,
    export_transfers_xlsx,
)


@pytest.fixture
def session() -> Session:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as database_session:
        yield database_session


@pytest.fixture
def report_data(session: Session) -> Broadband:
    broadband = Broadband(
        asset_code="BB-001",
        account="account-1",
        carrier="carrier-1",
        bound_name="Owner",
        monthly_fee_cents=12345,
        encrypted_password="opaque-encrypted-password",
    )
    department = Department(name="Operations")
    old_room = Room(name="305", room_type=RoomType.LIVE)
    new_room = Room(name="306", room_type=RoomType.LIVE)
    session.add_all([broadband, department, old_room, new_room])
    session.flush()
    old_assignment = Assignment(
        broadband_id=broadband.id,
        room_id=old_room.id,
        department_id=department.id,
        line_role="primary",
        starts_at=datetime(2026, 7, 1),
        ends_at=datetime(2026, 7, 10),
    )
    new_assignment = Assignment(
        broadband_id=broadband.id,
        room_id=new_room.id,
        department_id=department.id,
        line_role="backup",
        starts_at=datetime(2026, 7, 10),
    )
    session.add_all([old_assignment, new_assignment])
    session.flush()
    session.add(
        Transfer(
            old_assignment_id=old_assignment.id,
            new_assignment_id=new_assignment.id,
            reason="scheduled move",
            occurred_at=datetime(2026, 7, 10),
            operator_id="admin-1",
        )
    )
    session.commit()
    return broadband


def _worksheet_values(content: bytes) -> list[object]:
    workbook = load_workbook(BytesIO(content))
    return [cell.value for row in workbook.active.iter_rows() for cell in row]


def _csv_values(content: bytes) -> list[str]:
    return [value for row in csv.reader(StringIO(content.decode("utf-8"))) for value in row]


def test_default_xlsx_export_excludes_password(session: Session, report_data: Broadband, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_if_decrypted(*args: object, **kwargs: object) -> None:
        raise AssertionError("default export must not decrypt a broadband password")

    monkeypatch.setattr("app.services.exports.decrypt_secret", fail_if_decrypted, raising=False)

    values = _worksheet_values(export_assignments_xlsx(session))

    assert "opaque-encrypted-password" not in values
    assert "宽带密码" not in values
    assert report_data.asset_code in values
    assert "306" in values


def test_assignment_exports_use_assignments_effective_at_requested_time(
    session: Session, report_data: Broadband
) -> None:
    report_time = datetime(2026, 7, 5)

    csv_values = _csv_values(export_assignments_csv(session, now=report_time))
    workbook_values = _worksheet_values(export_assignments_xlsx(session, now=report_time))

    assert "305" in csv_values
    assert "306" not in csv_values
    assert "305" in workbook_values
    assert "306" not in workbook_values


def test_csv_and_xlsx_exports_escape_spreadsheet_formula_prefixes(session: Session, report_data: Broadband) -> None:
    report_data.asset_code = "=ASSET()"
    report_data.account = "+account"
    report_data.carrier = "-carrier"
    report_data.bound_name = "@owner"
    session.commit()

    csv_values = _csv_values(export_monthly_fees_csv(session))
    workbook_values = _worksheet_values(export_monthly_fees_xlsx(session))

    for value in ("'=ASSET()", "'+account", "'-carrier", "'@owner"):
        assert value in csv_values
        assert value in workbook_values


def test_transfer_history_csv_and_xlsx_include_transfer_fields(session: Session, report_data: Broadband) -> None:
    csv_content = export_transfers_csv(session).decode("utf-8")
    workbook_values = _worksheet_values(export_transfers_xlsx(session))

    assert "scheduled move" in csv_content
    assert "305" in csv_content
    assert "306" in csv_content
    assert "opaque-encrypted-password" not in csv_content
    assert "scheduled move" in workbook_values
    assert "宽带密码" not in workbook_values


def test_monthly_fee_csv_and_xlsx_include_cents_without_password(session: Session, report_data: Broadband) -> None:
    csv_content = export_monthly_fees_csv(session).decode("utf-8")
    workbook_values = _worksheet_values(export_monthly_fees_xlsx(session))

    assert "12345" in csv_content
    assert "opaque-encrypted-password" not in csv_content
    assert 12345 in workbook_values
    assert "宽带密码" not in workbook_values
