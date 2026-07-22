from datetime import datetime

from app.models.allocation import Assignment, LineRole, Transfer
from app.models.audit import AuditEvent


def test_assignment_and_transfer_capture_history() -> None:
    assignment = Assignment(
        broadband_id="bb-1",
        room_id="room-1",
        department_id="dept-1",
        line_role=LineRole.BACKUP,
        starts_at=datetime(2026, 7, 19),
    )
    transfer = Transfer(
        old_assignment_id="assignment-old",
        new_assignment_id="assignment-new",
        reason="network issue",
        occurred_at=datetime(2026, 7, 19),
        operator_id="admin-1",
    )

    assert assignment.line_role is LineRole.BACKUP
    assert transfer.reason == "network issue"


def test_audit_event_records_entity_action() -> None:
    event = AuditEvent(action="transfer", entity_type="broadband", entity_id="bb-1", actor_id="admin-1")

    assert event.action == "transfer"
