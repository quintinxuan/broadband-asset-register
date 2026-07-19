from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

from app.config import get_settings


def create_app() -> FastAPI:
    app = FastAPI(title="Broadband Asset Register")
    settings = get_settings()
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.secret_key,
        max_age=settings.session_minutes * 60,
        https_only=True,
        same_site="lax",
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/login", response_class=HTMLResponse)
    def login_page() -> str:
        return "<h1>管理员登录</h1>"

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
