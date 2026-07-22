"""One operational clock for China-facing workflows and UTC persistence."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import or_

from app.models.allocation import Assignment


OPERATOR_TIME_ZONE = ZoneInfo("Asia/Shanghai")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_utc(value: datetime) -> datetime:
    """Return an aware UTC instant; legacy SQLite values without tzinfo are UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def parse_operator_wall_time(value: datetime) -> datetime:
    """Interpret a datetime-local form value as China Standard Time and normalize it."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=OPERATOR_TIME_ZONE)
    return value.astimezone(timezone.utc)


def operator_datetime_local_value(value: datetime) -> str:
    return operator_time(value).strftime("%Y-%m-%dT%H:%M")


def operator_time(value: datetime) -> datetime:
    return normalize_utc(value).astimezone(OPERATOR_TIME_ZONE)


def format_operator_time(value: datetime) -> str:
    return operator_time(value).isoformat()


def assignment_effective_at(now: datetime | None = None) -> list[object]:
    """SQL predicate for assignments that are effective at one normalized UTC instant."""
    effective_at = normalize_utc(now or utc_now())
    return [
        Assignment.starts_at <= effective_at,
        or_(Assignment.ends_at.is_(None), Assignment.ends_at > effective_at),
    ]
