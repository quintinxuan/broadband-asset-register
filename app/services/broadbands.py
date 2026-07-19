from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.broadband import Broadband


def list_active_broadbands(session: Session) -> list[Broadband]:
    statement = select(Broadband).where(Broadband.is_active.is_(True)).order_by(Broadband.asset_code)
    return list(session.scalars(statement))
