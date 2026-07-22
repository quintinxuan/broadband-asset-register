import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import admin, allocation, audit, broadband, catalog  # noqa: F401
from app.models.admin import Admin
from app.models.base import Base


REVISION_TABLES = {
    "0001_initial_schema": {
        "alembic_version",
        "assignments",
        "audit_events",
        "broadbands",
        "departments",
        "rooms",
        "transfers",
    },
    "0002_admin_account": {
        "admins",
        "alembic_version",
        "assignments",
        "audit_events",
        "broadbands",
        "departments",
        "rooms",
        "transfers",
    },
    "head": {
        "admins",
        "alembic_version",
        "assignments",
        "audit_events",
        "broadband_attachments",
        "broadbands",
        "departments",
        "rooms",
        "transfers",
    },
}


def _upgrade_database(database_path: Path, revision: str, monkeypatch: pytest.MonkeyPatch):
    database_url = f"sqlite:///{database_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    get_settings.cache_clear()
    command.upgrade(Config("alembic.ini"), revision)
    return create_engine(database_url)


def test_container_copies_alembic_files_and_migrates_before_starting_uvicorn() -> None:
    dockerfile = Path("Dockerfile").read_text(encoding="utf-8")
    entrypoint = Path("deploy/entrypoint.sh").read_text(encoding="utf-8")

    assert "COPY alembic.ini ./" in dockerfile
    assert "COPY alembic ./alembic" in dockerfile
    assert "ENV PYTHONPATH=/app" in dockerfile
    assert "ENTRYPOINT [\"/app/deploy/entrypoint.sh\"]" in dockerfile
    assert "CMD [\"uvicorn\", \"app.main:app\"" in dockerfile
    assert entrypoint.index("alembic upgrade head") < entrypoint.index('exec "$@"')


def test_alembic_initializes_an_empty_database_to_head(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    try:
        engine = _upgrade_database(tmp_path / "fresh.db", "head", monkeypatch)
        assert set(inspect(engine).get_table_names()) == REVISION_TABLES["head"]
    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize("revision", ["0001_initial_schema", "0002_admin_account", "head"])
def test_alembic_staged_empty_database_upgrades_create_only_historical_tables(
    revision: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    try:
        engine = _upgrade_database(tmp_path / f"{revision}.db", revision, monkeypatch)
        assert set(inspect(engine).get_table_names()) == REVISION_TABLES[revision]
    finally:
        get_settings.cache_clear()


def test_alembic_head_ddl_ignores_runtime_metadata_columns(tmp_path: Path) -> None:
    database_path = tmp_path / "metadata-probe.db"
    database_url = f"sqlite:///{database_path.as_posix()}"
    probe = """
from alembic import command
from alembic.config import Config
from sqlalchemy import Column, String
from app.models import allocation, audit, broadband, catalog  # noqa: F401
from app.models.base import Base

Base.metadata.tables["broadbands"].append_column(Column("runtime_metadata_probe", String(32)))
command.upgrade(Config("alembic.ini"), "head")
"""
    environment = os.environ.copy()
    environment.update({"APP_ENV": "test", "DATABASE_URL": database_url})

    completed = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=Path.cwd(),
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    column_names = {column["name"] for column in inspect(create_engine(database_url)).get_columns("broadbands")}
    assert "encrypted_password" in column_names
    assert "runtime_metadata_probe" not in column_names


def test_alembic_downgrades_each_historical_revision(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    try:
        engine = _upgrade_database(tmp_path / "downgrade.db", "head", monkeypatch)
        config = Config("alembic.ini")

        command.downgrade(config, "0002_admin_account")
        assert set(inspect(engine).get_table_names()) == REVISION_TABLES["0002_admin_account"]

        command.downgrade(config, "0001_initial_schema")
        assert set(inspect(engine).get_table_names()) == REVISION_TABLES["0001_initial_schema"]

        command.downgrade(config, "base")
        assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    finally:
        get_settings.cache_clear()


def test_bootstrap_creates_the_single_administrator_once_and_never_outputs_password() -> None:
    from app.bootstrap_admin import AdministratorAlreadyInitialized, bootstrap_admin

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    password = f"Strong-{uuid4()}aA!"
    output: list[str] = []

    with Session(engine) as session:
        enrollment = bootstrap_admin(session, "admin", password, "Test Register")
        output.extend(enrollment.output_lines())

        assert session.query(Admin).count() == 1
        assert all("TOTP" not in line and "otpauth" not in line for line in enrollment.output_lines())
        assert password not in "\n".join(output)

        with pytest.raises(AdministratorAlreadyInitialized):
            bootstrap_admin(session, "another-admin", password, "Test Register")


def test_bootstrap_rejects_a_password_that_does_not_meet_the_policy() -> None:
    from app.bootstrap_admin import PasswordPolicyError, validate_password

    with pytest.raises(PasswordPolicyError):
        validate_password("not-strong")
