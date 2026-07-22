from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.broadband import Broadband


@dataclass(frozen=True)
class BroadbandListRow:
    id: str
    asset_code: str
    carrier: str | None
    has_password: bool


def list_active_broadbands(session: Session, query: str = "") -> list[BroadbandListRow]:
    query = query.strip()
    statement = (
        select(
            Broadband.id,
            Broadband.asset_code,
            Broadband.carrier,
            Broadband.encrypted_password.is_not(None).label("has_password"),
        )
        .where(Broadband.is_active.is_(True))
        .order_by(Broadband.asset_code)
    )
    if query:
        normalized_query = query.lower()
        statement = statement.where(
            or_(
                func.lower(Broadband.asset_code).contains(normalized_query, autoescape=True),
                func.lower(Broadband.carrier).contains(normalized_query, autoescape=True),
                func.lower(Broadband.account).contains(normalized_query, autoescape=True),
                func.lower(Broadband.bound_name).contains(normalized_query, autoescape=True),
                func.lower(Broadband.bound_phone).contains(normalized_query, autoescape=True),
            )
        )
    return [BroadbandListRow(*row) for row in session.execute(statement)]
