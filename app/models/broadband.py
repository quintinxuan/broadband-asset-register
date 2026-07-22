from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampedModel


class Broadband(TimestampedModel, Base):
    __tablename__ = "broadbands"

    asset_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    account: Mapped[str | None] = mapped_column(String(128), nullable=True)
    bound_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    bound_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    monthly_fee_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    carrier: Mapped[str | None] = mapped_column(String(64), nullable=True)
    encrypted_password: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    attachments: Mapped[list["BroadbandAttachment"]] = relationship(back_populates="broadband")
