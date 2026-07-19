from collections.abc import Callable

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import get_session
from app.services.audit import record_audit
from app.services.auth import require_admin
from app.services.exports import (
    export_assignments_csv,
    export_assignments_xlsx,
    export_monthly_fees_csv,
    export_monthly_fees_xlsx,
    export_transfers_csv,
    export_transfers_xlsx,
)

router = APIRouter(prefix="/reports", tags=["reports"])


def _export_response(
    session: Session,
    admin_id: str,
    exporter: Callable[[Session], bytes],
    filename: str,
    media_type: str,
) -> Response:
    record_audit(session, "report.export", "report", filename, admin_id, {"filename": filename})
    session.commit()
    return Response(
        exporter(session),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
    )


@router.get("/assignments.csv")
def assignments_csv(session: Session = Depends(get_session), admin=Depends(require_admin)) -> Response:
    return _export_response(session, admin.id, export_assignments_csv, "current-assignments.csv", "text/csv; charset=utf-8")


@router.get("/assignments.xlsx")
def assignments_xlsx(session: Session = Depends(get_session), admin=Depends(require_admin)) -> Response:
    return _export_response(
        session,
        admin.id,
        export_assignments_xlsx,
        "current-assignments.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.get("/transfers.csv")
def transfers_csv(session: Session = Depends(get_session), admin=Depends(require_admin)) -> Response:
    return _export_response(session, admin.id, export_transfers_csv, "transfer-history.csv", "text/csv; charset=utf-8")


@router.get("/transfers.xlsx")
def transfers_xlsx(session: Session = Depends(get_session), admin=Depends(require_admin)) -> Response:
    return _export_response(
        session,
        admin.id,
        export_transfers_xlsx,
        "transfer-history.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.get("/monthly-fees.csv")
def monthly_fees_csv(session: Session = Depends(get_session), admin=Depends(require_admin)) -> Response:
    return _export_response(session, admin.id, export_monthly_fees_csv, "monthly-fees.csv", "text/csv; charset=utf-8")


@router.get("/monthly-fees.xlsx")
def monthly_fees_xlsx(session: Session = Depends(get_session), admin=Depends(require_admin)) -> Response:
    return _export_response(
        session,
        admin.id,
        export_monthly_fees_xlsx,
        "monthly-fees.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
