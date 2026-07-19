from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.broadband import Broadband


def list_active_broadbands(session: Session) -> list[Broadband]:
    statement = select(Broadband).where(Broadband.is_active.is_(True)).order_by(Broadband.asset_code)
    return list(session.scalars(statement))


def broadband_list_row(broadband: Broadband) -> dict[str, str | None]:
    return {
        "asset_code": broadband.asset_code,
        "carrier": broadband.carrier,
        "password": "••••••••" if broadband.encrypted_password else None,
    }
