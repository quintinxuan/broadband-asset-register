from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.broadband import Broadband
from app.models.catalog import Department, Room
from app.models.allocation import Assignment
from app.routers._security import csrf_token, require_csrf
from app.services.allocation import AllocationConflict, PrimaryLineConflict, transfer_broadband
from app.services.auth import require_admin
from app.services.operational_time import (
    assignment_effective_at,
    operator_datetime_local_value,
    parse_operator_wall_time,
    utc_now,
)

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parents[1] / "templates")
TRANSFER_ERROR_MESSAGES = {
    "broadband-conflict": "\u8be5\u5bbd\u5e26\u5728\u8be5\u65f6\u95f4\u5df2\u88ab\u5360\u7528",
    "primary-conflict": "\u8be5\u76f4\u64ad\u95f4\u5df2\u6709\u4e3b\u7ebf",
    "invalid-target": "\u76ee\u6807\u8d44\u6599\u4e0d\u53ef\u7528\uff0c\u8bf7\u68c0\u67e5\u623f\u95f4\u3001\u90e8\u95e8\u548c\u7ebf\u8def\u89d2\u8272",
}


def _broadband_or_404(session: Session, broadband_id: str) -> Broadband:
    broadband = session.get(Broadband, broadband_id)
    if broadband is None:
        raise HTTPException(status_code=404, detail="Broadband not found")
    return broadband


def _transfer_error_redirect(broadband_id: str, error_code: str) -> RedirectResponse:
    return RedirectResponse(f"/broadbands/{broadband_id}/transfer?error={error_code}", status_code=303)


@router.get("/assignments")
def assignment_management(
    request: Request, session: Session = Depends(get_session), _admin=Depends(require_admin)
):
    active_broadbands = list(
        session.scalars(select(Broadband).where(Broadband.is_active.is_(True)).order_by(Broadband.asset_code))
    )
    rooms = list(session.scalars(select(Room).where(Room.is_active.is_(True)).order_by(Room.name)))
    current_assignments = session.execute(
        select(Assignment, Broadband)
        .join(Broadband, Broadband.id == Assignment.broadband_id)
        .where(*assignment_effective_at(utc_now()))
        .order_by(Assignment.room_id, Assignment.line_role, Broadband.asset_code, Broadband.id)
    )
    assignments_by_room: dict[str, dict[str, list[Broadband]]] = {}
    for assignment, broadband in current_assignments:
        room_assignments = assignments_by_room.setdefault(assignment.room_id, {})
        room_assignments.setdefault(assignment.line_role.value, []).append(broadband)
    return templates.TemplateResponse(
        request,
        "assignments/list.html",
        {
            "active_broadbands": active_broadbands,
            "assignments_by_room": assignments_by_room,
            "rooms": rooms,
        },
    )


@router.get("/broadbands/{broadband_id}/transfer")
def transfer_form(
    broadband_id: str, request: Request, session: Session = Depends(get_session), _admin=Depends(require_admin)
):
    return templates.TemplateResponse(
        request,
        "assignments/transfer.html",
        {
            "broadband": _broadband_or_404(session, broadband_id),
            "rooms": list(session.scalars(select(Room).where(Room.is_active.is_(True)).order_by(Room.name))),
            "departments": list(
                session.scalars(select(Department).where(Department.is_active.is_(True)).order_by(Department.name))
            ),
            "now": operator_datetime_local_value(utc_now()),
            "csrf_token": csrf_token(request),
            "error_message": TRANSFER_ERROR_MESSAGES.get(request.query_params.get("error")),
        },
    )


@router.post("/broadbands/{broadband_id}/transfer")
def transfer_submit(
    broadband_id: str,
    request: Request,
    csrf_token_value: str = Form("", alias="csrf_token"),
    target_room_id: str = Form(),
    target_department_id: str = Form(),
    line_role: str = Form(),
    occurred_at: datetime = Form(),
    reason: str = Form(),
    session: Session = Depends(get_session),
    admin=Depends(require_admin),
) -> RedirectResponse:
    require_csrf(request, csrf_token_value)
    _broadband_or_404(session, broadband_id)
    try:
        transfer_broadband(
            session,
            broadband_id,
            target_room_id,
            target_department_id,
            line_role,
            parse_operator_wall_time(occurred_at),
            reason,
            admin.id,
        )
        session.commit()
    except AllocationConflict:
        session.rollback()
        return _transfer_error_redirect(broadband_id, "broadband-conflict")
    except PrimaryLineConflict:
        session.rollback()
        return _transfer_error_redirect(broadband_id, "primary-conflict")
    except ValueError:
        session.rollback()
        return _transfer_error_redirect(broadband_id, "invalid-target")
    return RedirectResponse("/broadbands", status_code=303)
