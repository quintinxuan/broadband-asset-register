from sqlalchemy import create_engine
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
