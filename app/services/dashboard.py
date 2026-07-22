from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from app.models.allocation import Assignment, Transfer
from app.models.catalog import Room
from app.services.operational_time import assignment_effective_at, format_operator_time, normalize_utc, operator_time


@dataclass(frozen=True)
class TimelineSegment:
    room: str
    line_role: str
    starts_at: datetime
    ends_at: datetime | None

    def as_dict(self) -> dict[str, str | None]:
        values = asdict(self)
        values["starts_at"] = format_operator_time(self.starts_at)
        values["ends_at"] = format_operator_time(self.ends_at) if self.ends_at else None
        return values


@dataclass(frozen=True)
class BroadbandTimeline:
    current_room: str | None
    recent_transfer_count: int
    segments: list[TimelineSegment]
    has_conflict: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "current_room": self.current_room,
            "recent_transfer_count": self.recent_transfer_count,
            "segments": [segment.as_dict() for segment in self.segments],
            "has_conflict": self.has_conflict,
        }


def _has_overlapping_assignments(session: Session, broadband_id: str) -> bool:
    other = Assignment.__table__.alias("other_assignment")
    overlapping_assignment = exists(
        select(1).select_from(other).where(
            other.c.broadband_id == Assignment.broadband_id,
            other.c.id != Assignment.id,
            or_(Assignment.ends_at.is_(None), other.c.starts_at < Assignment.ends_at),
            or_(other.c.ends_at.is_(None), Assignment.starts_at < other.c.ends_at),
        )
    )
    return bool(
        session.scalar(
            select(exists().where(Assignment.broadband_id == broadband_id, overlapping_assignment))
        )
    )


def get_broadband_timeline(session: Session, broadband_id: str, now: datetime) -> BroadbandTimeline:
    """Return non-sensitive assignment history and current integrity status for one broadband."""
    now = normalize_utc(now)
    rows = list(
        session.execute(
            select(Assignment, Room.name)
            .join(Room, Room.id == Assignment.room_id)
            .where(Assignment.broadband_id == broadband_id)
            .order_by(Assignment.starts_at, Assignment.id)
        )
    )
    segments = [
        TimelineSegment(
            room=room_name,
            line_role=assignment.line_role.value,
            starts_at=operator_time(assignment.starts_at),
            ends_at=operator_time(assignment.ends_at) if assignment.ends_at else None,
        )
        for assignment, room_name in rows
    ]
    current_room = session.scalar(
        select(Room.name)
        .join(Assignment, Assignment.room_id == Room.id)
        .where(
            Assignment.broadband_id == broadband_id,
            *assignment_effective_at(now),
        )
        .order_by(Assignment.starts_at.desc(), Assignment.id.desc())
        .limit(1)
    )
    recent_transfer_count = session.scalar(
        select(func.count(Transfer.id))
        .join(Assignment, Transfer.new_assignment_id == Assignment.id)
        .where(
            Assignment.broadband_id == broadband_id,
            Transfer.occurred_at >= now - timedelta(days=30),
            Transfer.occurred_at <= now,
        )
    )
    return BroadbandTimeline(
        current_room=current_room,
        recent_transfer_count=recent_transfer_count or 0,
        segments=segments,
        has_conflict=_has_overlapping_assignments(session, broadband_id),
    )
