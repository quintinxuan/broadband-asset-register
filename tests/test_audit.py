from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import allocation, audit, broadband, catalog  # noqa: F401
from app.models.base import Base
from app.models.audit import AuditEvent
from app.services.audit import record_audit


def test_record_audit_persists_entity_action() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        event = record_audit(session, "transfer", "broadband", "bb-1", "admin-1", {"room": "306"})
        session.commit()

        saved = session.get(AuditEvent, event.id)

    assert saved is not None
    assert saved.action == "transfer"
    assert saved.metadata_json == {"room": "306"}
