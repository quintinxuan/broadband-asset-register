from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.catalog import Department, Room, RoomType
from app.routers._security import csrf_token, require_csrf
from app.services.audit import record_audit
from app.services.auth import require_admin

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parents[1] / "templates")


@router.get("/rooms")
def room_list(request: Request, session: Session = Depends(get_session), _admin=Depends(require_admin)):
    rooms = list(session.scalars(select(Room).where(Room.is_active.is_(True)).order_by(Room.name)))
    return templates.TemplateResponse(request, "catalog/rooms.html", {"rooms": rooms, "csrf_token": csrf_token(request)})


@router.post("/rooms")
def room_create(
    request: Request,
    csrf_token_value: str = Form("", alias="csrf_token"),
    name: str = Form(),
    room_type: RoomType = Form(),
    session: Session = Depends(get_session),
    admin=Depends(require_admin),
) -> RedirectResponse:
    require_csrf(request, csrf_token_value)
    room = Room(name=name.strip(), room_type=room_type)
    session.add(room)
    session.flush()
    record_audit(session, "room.create", "room", room.id, admin.id)
    session.commit()
    return RedirectResponse("/rooms", status_code=303)


@router.get("/departments")
def department_list(request: Request, session: Session = Depends(get_session), _admin=Depends(require_admin)):
    departments = list(session.scalars(select(Department).where(Department.is_active.is_(True)).order_by(Department.name)))
    return templates.TemplateResponse(
        request,
        "catalog/departments.html",
        {"departments": departments, "csrf_token": csrf_token(request)},
    )


@router.post("/departments")
def department_create(
    request: Request,
    csrf_token_value: str = Form("", alias="csrf_token"),
    name: str = Form(),
    session: Session = Depends(get_session),
    admin=Depends(require_admin),
) -> RedirectResponse:
    require_csrf(request, csrf_token_value)
    department = Department(name=name.strip())
    session.add(department)
    session.flush()
    record_audit(session, "department.create", "department", department.id, admin.id)
    session.commit()
    return RedirectResponse("/departments", status_code=303)
