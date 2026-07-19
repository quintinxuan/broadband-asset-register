from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampedModel


class LineRole(StrEnum):
    PRIMARY = "primary"
    BACKUP = "backup"


class Assignment(TimestampedModel, Base):
    __tablename__ = "assignments"

    broadband_id: Mapped[str] = mapped_column(ForeignKey("broadbands.id"), index=True)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id"), index=True)
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.id"), index=True)
    line_role: Mapped[LineRole] = mapped_column(Enum(LineRole))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    purpose: Mapped[str | None] = mapped_column(String(200), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class Transfer(TimestampedModel, Base):
    __tablename__ = "transfers"

    old_assignment_id: Mapped[str | None] = mapped_column(ForeignKey("assignments.id"), nullable=True)
    new_assignment_id: Mapped[str] = mapped_column(ForeignKey("assignments.id"))
    reason: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    operator_id: Mapped[str] = mapped_column(String(36))

    old_assignment: Mapped[Assignment | None] = relationship(foreign_keys=[old_assignment_id])
    new_assignment: Mapped[Assignment] = relationship(foreign_keys=[new_assignment_id])
