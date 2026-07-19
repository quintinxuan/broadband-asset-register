from enum import StrEnum

from sqlalchemy import Boolean, Enum, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampedModel


class RoomType(StrEnum):
    LIVE = "live"
    NORMAL = "normal"


class Department(TimestampedModel, Base):
    __tablename__ = "departments"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Room(TimestampedModel, Base):
    __tablename__ = "rooms"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    room_type: Mapped[RoomType] = mapped_column(Enum(RoomType), default=RoomType.NORMAL)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("is_active", True)
        super().__init__(**kwargs)
