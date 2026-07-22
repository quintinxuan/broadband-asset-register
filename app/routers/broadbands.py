from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import PlainTextResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session
from app.models.attachment import BroadbandAttachment
from app.models.allocation import Assignment
from app.models.broadband import Broadband
from app.routers._security import csrf_token, require_csrf
from app.services.audit import record_audit
from app.services.auth import require_admin
from app.services.broadbands import broadband_list_row, list_active_broadbands
from app.services.crypto import decrypt_secret, encrypt_secret
from app.services.operational_time import assignment_effective_at, utc_now

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parents[1] / "templates")
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
IMAGE_TYPES = {
    "image/jpeg": (".jpg", b"\xff\xd8\xff"),
    "image/png": (".png", b"\x89PNG\r\n\x1a\n"),
    "image/webp": (".webp", b"RIFF"),
}


def _get_broadband(session: Session, broadband_id: str) -> Broadband:
    broadband = session.get(Broadband, broadband_id)
    if broadband is None:
        raise HTTPException(status_code=404, detail="Broadband not found")
    return broadband


async def _save_attachment(upload: UploadFile, broadband: Broadband) -> tuple[BroadbandAttachment, Path]:
    if upload.content_type not in IMAGE_TYPES:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG, and WebP images are accepted")
    content = await upload.read(MAX_ATTACHMENT_BYTES + 1)
    suffix, signature = IMAGE_TYPES[upload.content_type]
    if len(content) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(status_code=413, detail="Attachment exceeds 10 MiB")
    if not content.startswith(signature):
        raise HTTPException(status_code=415, detail="Attachment content does not match its image type")
    if upload.content_type == "image/webp" and content[8:12] != b"WEBP":
        raise HTTPException(status_code=415, detail="Attachment content does not match its image type")

    stored_filename = f"{uuid4()}{suffix}"
    uploads_dir = get_settings().uploads_dir
    uploads_dir.mkdir(parents=True, exist_ok=True)
    (uploads_dir / stored_filename).write_bytes(content)
    return (
        BroadbandAttachment(
            broadband_id=broadband.id,
            stored_filename=stored_filename,
            display_name=Path(upload.filename or "attachment").name,
            content_type=upload.content_type,
            size_bytes=len(content),
        ),
        uploads_dir / stored_filename,
    )


def _commit(session: Session, attachment_path: Path | None = None) -> None:
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        if attachment_path:
            attachment_path.unlink(missing_ok=True)
        raise HTTPException(status_code=409, detail="Asset code must be unique") from error
    except Exception:
        session.rollback()
        if attachment_path:
            attachment_path.unlink(missing_ok=True)
        raise


def _parse_monthly_fee(value: str) -> int | None:
    if not value.strip():
        return None
    try:
        return int(value)
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Monthly fee must be a whole number of cents") from error


def _set_broadband_fields(
    broadband: Broadband,
    asset_code: str,
    account: str,
    bound_name: str,
    bound_phone: str,
    monthly_fee_cents: str,
    carrier: str,
    note: str,
    password: str,
) -> None:
    monthly_fee = _parse_monthly_fee(monthly_fee_cents)
    broadband.asset_code = asset_code.strip()
    broadband.account = account.strip() or None
    broadband.bound_name = bound_name.strip() or None
    broadband.bound_phone = bound_phone.strip() or None
    broadband.monthly_fee_cents = monthly_fee
    broadband.carrier = carrier.strip() or None
    broadband.note = note.strip() or None
    if password:
        broadband.encrypted_password = encrypt_secret(password, get_settings().password_encryption_key)


@router.get("/broadbands")
def broadband_list(
    request: Request, q: str = "", session: Session = Depends(get_session), _admin=Depends(require_admin)
):
    query = q.strip()
    return templates.TemplateResponse(
        request,
        "broadbands/list.html",
        {
            "broadbands": [broadband_list_row(item) | {"id": item.id} for item in list_active_broadbands(session, query)],
            "csrf_token": csrf_token(request),
            "query": query,
        },
    )


@router.get("/broadbands/new")
def broadband_create_form(request: Request, _admin=Depends(require_admin)):
    return templates.TemplateResponse(request, "broadbands/form.html", {"broadband": None, "csrf_token": csrf_token(request)})


@router.post("/broadbands")
async def broadband_create(
    request: Request,
    csrf_token_value: str = Form("", alias="csrf_token"),
    asset_code: str = Form(),
    account: str = Form(""),
    bound_name: str = Form(""),
    bound_phone: str = Form(""),
    monthly_fee_cents: str = Form(""),
    carrier: str = Form(""),
    password: str = Form(""),
    note: str = Form(""),
    attachment: UploadFile | None = File(None),
    session: Session = Depends(get_session),
    admin=Depends(require_admin),
) -> RedirectResponse:
    require_csrf(request, csrf_token_value)
    broadband = Broadband()
    _set_broadband_fields(broadband, asset_code, account, bound_name, bound_phone, monthly_fee_cents, carrier, note, password)
    if not broadband.asset_code:
        raise HTTPException(status_code=422, detail="Asset code is required")
    session.add(broadband)
    session.flush()
    record_audit(session, "broadband.create", "broadband", broadband.id, admin.id)
    attachment_path = None
    if attachment and attachment.filename:
        saved_attachment, attachment_path = await _save_attachment(attachment, broadband)
        session.add(saved_attachment)
        record_audit(session, "broadband.attachment", "broadband", broadband.id, admin.id)
    _commit(session, attachment_path)
    return RedirectResponse("/broadbands", status_code=303)


@router.get("/broadbands/{broadband_id}/edit")
def broadband_edit_form(
    broadband_id: str, request: Request, session: Session = Depends(get_session), _admin=Depends(require_admin)
):
    return templates.TemplateResponse(
        request, "broadbands/form.html", {"broadband": _get_broadband(session, broadband_id), "csrf_token": csrf_token(request)}
    )


@router.post("/broadbands/{broadband_id}/edit")
async def broadband_edit(
    broadband_id: str,
    request: Request,
    csrf_token_value: str = Form("", alias="csrf_token"),
    asset_code: str = Form(),
    account: str = Form(""),
    bound_name: str = Form(""),
    bound_phone: str = Form(""),
    monthly_fee_cents: str = Form(""),
    carrier: str = Form(""),
    password: str = Form(""),
    note: str = Form(""),
    attachment: UploadFile | None = File(None),
    session: Session = Depends(get_session),
    admin=Depends(require_admin),
) -> RedirectResponse:
    require_csrf(request, csrf_token_value)
    broadband = _get_broadband(session, broadband_id)
    _set_broadband_fields(broadband, asset_code, account, bound_name, bound_phone, monthly_fee_cents, carrier, note, password)
    record_audit(session, "broadband.edit", "broadband", broadband.id, admin.id)
    attachment_path = None
    if attachment and attachment.filename:
        saved_attachment, attachment_path = await _save_attachment(attachment, broadband)
        session.add(saved_attachment)
        record_audit(session, "broadband.attachment", "broadband", broadband.id, admin.id)
    _commit(session, attachment_path)
    return RedirectResponse("/broadbands", status_code=303)


@router.post("/broadbands/{broadband_id}/deactivate")
def broadband_deactivate(
    broadband_id: str,
    request: Request,
    csrf_token_value: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
    admin=Depends(require_admin),
) -> RedirectResponse:
    require_csrf(request, csrf_token_value)
    broadband = _get_broadband(session, broadband_id)
    effective_assignment = session.scalar(
        select(Assignment.id).where(
            Assignment.broadband_id == broadband.id,
            *assignment_effective_at(utc_now()),
        )
    )
    if effective_assignment is not None:
        raise HTTPException(status_code=409, detail="Cannot deactivate a broadband with an effective assignment")
    broadband.is_active = False
    record_audit(session, "broadband.deactivate", "broadband", broadband.id, admin.id)
    session.commit()
    return RedirectResponse("/broadbands", status_code=303)


@router.post("/broadbands/{broadband_id}/reveal")
def broadband_reveal(
    broadband_id: str,
    request: Request,
    csrf_token_value: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
    admin=Depends(require_admin),
) -> PlainTextResponse:
    require_csrf(request, csrf_token_value)
    broadband = _get_broadband(session, broadband_id)
    if not broadband.encrypted_password:
        raise HTTPException(status_code=404, detail="No credential is stored")
    credential = decrypt_secret(broadband.encrypted_password, get_settings().password_encryption_key)
    record_audit(session, "broadband.reveal", "broadband", broadband.id, admin.id)
    session.commit()
    return PlainTextResponse(credential, headers={"Cache-Control": "no-store"})
