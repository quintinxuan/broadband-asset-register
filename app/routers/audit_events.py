from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.audit import AuditEvent
from app.services.auth import require_admin
from app.services.operational_time import format_operator_time


router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parents[1] / "templates")


@router.get("/audit-events")
def audit_event_list(
    request: Request, session: Session = Depends(get_session), _admin=Depends(require_admin)
):
    events = list(session.scalars(select(AuditEvent).order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc()).limit(100)))
    return templates.TemplateResponse(
        request,
        "audit-events/list.html",
        {"events": events, "format_operator_time": format_operator_time},
    )
