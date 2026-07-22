from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import admin, allocation, audit, broadband, catalog  # noqa: F401
from app.models.base import Base
from app.services.auth import authenticate_admin, create_admin, hash_password, verify_password


def test_password_hash_verifies_only_correct_password() -> None:
    password_hash = hash_password("correct horse battery staple")

    assert verify_password("correct horse battery staple", password_hash) is True
    assert verify_password("not the password", password_hash) is False


def test_authenticate_admin_requires_only_the_password() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        admin = create_admin(session, "admin", "correct password")
        session.commit()

        authenticated = authenticate_admin(session, "admin", "correct password")

    assert authenticated is not None
    assert authenticate_admin(session, "admin", "incorrect") is None
