from fastapi.testclient import TestClient

from app.main import create_app


def test_login_page_is_available() -> None:
    response = TestClient(create_app()).get("/login")

    assert response.status_code == 200
    assert "管理员登录" in response.text


def test_logout_redirects_to_login() -> None:
    response = TestClient(create_app()).post("/logout", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/login"
