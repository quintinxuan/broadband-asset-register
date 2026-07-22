from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from app.db import get_session
from app.models.allocation import Assignment, Transfer
from app.models.broadband import Broadband
from app.models.catalog import Room
from app.services.auth import require_admin
from app.services.operational_time import format_operator_time


router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parents[1] / "templates")


@router.get("/transfer-history")
def transfer_history_list(
    request: Request, session: Session = Depends(get_session), _admin=Depends(require_admin)
):
    new_assignment = aliased(Assignment, name="new_assignment")
    old_assignment = aliased(Assignment, name="old_assignment")
    new_room = aliased(Room, name="new_room")
    old_room = aliased(Room, name="old_room")
    statement = (
        select(
            Transfer.occurred_at,
            Broadband.asset_code,
            old_room.name.label("old_room"),
            new_room.name.label("new_room"),
            new_assignment.line_role,
            Transfer.reason,
        )
        .join(new_assignment, Transfer.new_assignment_id == new_assignment.id)
        .join(Broadband, new_assignment.broadband_id == Broadband.id)
        .outerjoin(old_assignment, Transfer.old_assignment_id == old_assignment.id)
        .outerjoin(old_room, old_assignment.room_id == old_room.id)
        .join(new_room, new_assignment.room_id == new_room.id)
        .order_by(Transfer.occurred_at.desc(), Transfer.id.desc())
        .limit(100)
    )
    transfers = session.execute(statement).mappings().all()
    return templates.TemplateResponse(
        request,
        "transfer-history/list.html",
        {"transfers": transfers, "format_operator_time": format_operator_time},
    )
