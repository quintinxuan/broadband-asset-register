from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.broadband import Broadband
from app.services.auth import require_admin
from app.services.dashboard import get_broadband_timeline

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parents[1] / "templates")


def _broadband_or_404(session: Session, broadband_id: str) -> Broadband:
    broadband = session.get(Broadband, broadband_id)
    if broadband is None:
        raise HTTPException(status_code=404, detail="Broadband not found")
    return broadband


@router.get("/")
def dashboard_page(
    request: Request, session: Session = Depends(get_session)
):
    if not request.session.get("admin_id"):
        return RedirectResponse("/login", status_code=303)
    require_admin(request, session)
    broadbands = list(session.scalars(select(Broadband).where(Broadband.is_active.is_(True)).order_by(Broadband.asset_code)))
    selected_broadband = broadbands[0] if broadbands else None
    timeline = (
        get_broadband_timeline(session, selected_broadband.id, datetime.now(timezone.utc)) if selected_broadband else None
    )
    return templates.TemplateResponse(
        request,
        "dashboard/index.html",
        {"broadbands": broadbands, "selected_broadband": selected_broadband, "timeline": timeline},
    )


@router.get("/api/broadbands/{broadband_id}/timeline")
def broadband_timeline(
    broadband_id: str,
    request: Request,
    session: Session = Depends(get_session),
    _admin=Depends(require_admin),
):
    _broadband_or_404(session, broadband_id)
    timeline = get_broadband_timeline(session, broadband_id, datetime.now(timezone.utc))
    if request.headers.get("HX-Request") == "true":
        return templates.TemplateResponse(request, "dashboard/timeline.html", {"timeline": timeline})
    return JSONResponse(timeline.as_dict())
