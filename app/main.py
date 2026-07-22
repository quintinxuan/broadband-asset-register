from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from app.config import get_settings
from app.db import get_session
from app.models.admin import Admin
from app.routers._security import csrf_token, require_csrf
from app.services.audit import record_audit
from app.services.auth import LoginRateLimiter, authenticate_admin
from app.routers import assignments, audit_events, broadbands, catalog, dashboard, reports, transfer_history


CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "connect-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)


def create_app() -> FastAPI:
    app = FastAPI(title="Broadband Asset Register")
    templates = Jinja2Templates(directory="app/templates")
    settings = get_settings()
    limiter = LoginRateLimiter(max_attempts=5, window=timedelta(minutes=15))
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.secret_key,
        max_age=settings.session_minutes * 60,
        https_only=True,
        same_site="lax",
    )
    app.mount("/static", StaticFiles(directory="app/static"), name="static")
    app.include_router(broadbands.router)
    app.include_router(catalog.router)
    app.include_router(assignments.router)
    app.include_router(audit_events.router)
    app.include_router(dashboard.router)
    app.include_router(reports.router)
    app.include_router(transfer_history.router)

    @app.middleware("http")
    async def set_content_security_policy(request: Request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        return response

    def audit_login_outcome(
        session: Session, action: str, username: str, client_ip: str, authenticated_admin: Admin | None = None
    ) -> None:
        record_audit(
            session,
            action,
            "login",
            authenticated_admin.id if authenticated_admin else "login",
            authenticated_admin.id if authenticated_admin else "anonymous",
            {"username": username, "client_ip": client_ip},
        )
        session.commit()

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/login", response_class=HTMLResponse)
    def login_page(request: Request, error: bool = False):
        return templates.TemplateResponse(request, "login.html", {"csrf_token": csrf_token(request), "error": error})

    @app.post("/login")
    def login(
        request: Request,
        username: str = Form(),
        password: str = Form(),
        csrf_token_value: str = Form("", alias="csrf_token"),
        session: Session = Depends(get_session),
    ) -> RedirectResponse:
        require_csrf(request, csrf_token_value)
        now = datetime.now(timezone.utc)
        client_ip = request.client.host if request.client else "unknown"
        blocked, transitioned = limiter.check_blocked(client_ip, username, now)
        if blocked:
            if transitioned:
                audit_login_outcome(session, "auth.login.rate_limited", username, client_ip)
            return RedirectResponse("/login?error=1", status_code=303)
        admin = authenticate_admin(session, username, password)
        if admin is None:
            limiter.record_failure(client_ip, username, now)
            audit_login_outcome(session, "auth.login.failure", username, client_ip)
            return RedirectResponse("/login?error=1", status_code=303)
        request.session["admin_id"] = admin.id
        audit_login_outcome(session, "auth.login.success", username, client_ip, admin)
        return RedirectResponse("/", status_code=303)

    @app.post("/logout")
    def logout(request: Request) -> RedirectResponse:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)

    return app


app = create_app()
from datetime import datetime, timedelta, timezone
