import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import admin, allocation, audit, broadband, catalog  # noqa: F401
from app.models.admin import Admin
from app.models.base import Base


def test_only_one_admin_account_can_exist() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([
            Admin(username="admin", password_hash="one", totp_secret="secret-one"),
            Admin(username="other", password_hash="two", totp_secret="secret-two"),
        ])

        with pytest.raises(IntegrityError):
            session.commit()
