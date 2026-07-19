from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampedModel


class BroadbandAttachment(TimestampedModel, Base):
    __tablename__ = "broadband_attachments"

    broadband_id: Mapped[str] = mapped_column(ForeignKey("broadbands.id"), index=True)
    stored_filename: Mapped[str] = mapped_column(String(64), unique=True)
    display_name: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(32))
    size_bytes: Mapped[int] = mapped_column(Integer)

    broadband: Mapped["Broadband"] = relationship(back_populates="attachments")
