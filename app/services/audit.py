from collections.abc import Mapping

from sqlalchemy.orm import Session

from app.models.audit import AuditEvent


def record_audit(
    session: Session,
    action: str,
    entity_type: str,
    entity_id: str,
    actor_id: str,
    metadata: Mapping[str, object] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_id=actor_id,
        metadata_json=dict(metadata or {}),
    )
    session.add(event)
    return event
