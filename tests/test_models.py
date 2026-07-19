import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.base import Base
from app.models.broadband import Broadband
from app.models.catalog import Room, RoomType


@pytest.fixture
def session() -> Session:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as database_session:
        yield database_session


def test_broadband_asset_code_is_unique(session: Session) -> None:
    session.add_all([Broadband(asset_code="BB-001"), Broadband(asset_code="BB-001")])

    with pytest.raises(IntegrityError):
        session.commit()


def test_room_defaults_to_active() -> None:
    room = Room(name="306", room_type=RoomType.LIVE)

    assert room.is_active is True
