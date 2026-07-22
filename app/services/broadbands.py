from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.broadband import Broadband


def list_active_broadbands(session: Session, query: str = "") -> list[Broadband]:
    query = query.strip()
    statement = select(Broadband).where(Broadband.is_active.is_(True)).order_by(Broadband.asset_code)
    if query:
        normalized_query = query.lower()
        statement = statement.where(
            or_(
                func.lower(Broadband.asset_code).contains(normalized_query),
                func.lower(Broadband.carrier).contains(normalized_query),
                func.lower(Broadband.account).contains(normalized_query),
                func.lower(Broadband.bound_name).contains(normalized_query),
                func.lower(Broadband.bound_phone).contains(normalized_query),
            )
        )
    return list(session.scalars(statement))


def broadband_list_row(broadband: Broadband) -> dict[str, str | None]:
    return {
        "asset_code": broadband.asset_code,
        "carrier": broadband.carrier,
        "password": "••••••••" if broadband.encrypted_password else None,
    }
