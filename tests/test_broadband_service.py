from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.models.broadband import Broadband
from app.models.base import Base
from app.services.broadbands import list_active_broadbands


def test_list_active_broadbands_excludes_deactivated_records() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([
            Broadband(asset_code="BB-001", encrypted_password="secret", is_active=True),
            Broadband(asset_code="BB-002", encrypted_password="secret", is_active=False),
        ])
        session.commit()

        broadbands = list_active_broadbands(session)

    assert [item.asset_code for item in broadbands] == ["BB-001"]
    assert broadbands[0].has_password is True
    assert not hasattr(broadbands[0], "encrypted_password")


def test_list_active_broadbands_selects_password_presence_without_ciphertext() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    selected_statements: list[str] = []

    @event.listens_for(engine, "before_cursor_execute")
    def capture_statement(_connection, _cursor, statement, _parameters, _context, _executemany) -> None:
        if statement.lstrip().upper().startswith("SELECT"):
            selected_statements.append(statement)

    with Session(engine) as session:
        session.add_all([
            Broadband(asset_code="BB-001", encrypted_password="ciphertext-must-not-be-selected"),
            Broadband(asset_code="BB-002", encrypted_password=None),
        ])
        session.commit()

        rows = list_active_broadbands(session)

    assert [(row.asset_code, row.has_password) for row in rows] == [("BB-001", True), ("BB-002", False)]
    assert all(not hasattr(row, "encrypted_password") for row in rows)
    list_select = selected_statements[-1]
    assert "broadbands.encrypted_password IS NOT NULL AS has_password" in list_select
    assert "ciphertext-must-not-be-selected" not in list_select
