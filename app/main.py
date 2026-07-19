from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from app.config import get_settings
from app.db import get_session
from app.services.auth import LoginRateLimiter, authenticate_admin
from app.routers import assignments, broadbands, catalog


def create_app() -> FastAPI:
    app = FastAPI(title="Broadband Asset Register")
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

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/login", response_class=HTMLResponse)
    def login_page() -> str:
        return "<h1>管理员登录</h1>"

    @app.post("/login")
    def login(
        request: Request,
        username: str = Form(),
        password: str = Form(),
        code: str = Form(),
        session: Session = Depends(get_session),
    ) -> RedirectResponse:
        now = datetime.now(timezone.utc)
        client_ip = request.client.host if request.client else "unknown"
        if limiter.is_blocked(client_ip, username, now):
            return RedirectResponse("/login", status_code=303)
        admin = authenticate_admin(session, username, password, code)
        if admin is None:
            limiter.record_failure(client_ip, username, now)
            return RedirectResponse("/login", status_code=303)
        request.session["admin_id"] = admin.id
        return RedirectResponse("/", status_code=303)

    @app.post("/logout")
    def logout(request: Request) -> RedirectResponse:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)

    @app.get("/")
    def dashboard(request: Request):
        if not request.session.get("admin_id"):
            return RedirectResponse("/login", status_code=303)
        return HTMLResponse("<h1>直播间网络看板</h1>")

    return app


app = create_app()
from datetime import datetime, timedelta, timezone
