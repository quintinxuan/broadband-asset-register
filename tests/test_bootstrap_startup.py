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
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import admin, allocation, attachment, audit, broadband, catalog  # noqa: F401
from app.models.admin import Admin
from app.models.base import Base


TIMESTAMP_COLUMNS = (
    ("id", "VARCHAR(36)", False, None),
    ("created_at", "DATETIME", False, "CURRENT_TIMESTAMP"),
    ("updated_at", "DATETIME", False, "CURRENT_TIMESTAMP"),
)


def _table_manifest(
    columns: tuple[tuple[str, str, bool, str | None], ...],
    *,
    unique_constraints: tuple[tuple[str, ...], ...] = (),
    foreign_keys: tuple[tuple[tuple[str, ...], str, tuple[str, ...]], ...] = (),
    indexes: tuple[tuple[str, tuple[str, ...], bool], ...] = (),
) -> dict[str, object]:
    return {
        "columns": columns,
        "primary_key": ("id",),
        "unique_constraints": frozenset(unique_constraints),
        "foreign_keys": frozenset(foreign_keys),
        "indexes": frozenset(indexes),
    }


HISTORICAL_SCHEMA = {
    "broadbands": _table_manifest(
        (
            ("asset_code", "VARCHAR(32)", False, None),
            ("account", "VARCHAR(128)", True, None),
            ("bound_name", "VARCHAR(100)", True, None),
            ("bound_phone", "VARCHAR(32)", True, None),
            ("monthly_fee_cents", "INTEGER", True, None),
            ("carrier", "VARCHAR(64)", True, None),
            ("encrypted_password", "TEXT", True, None),
            ("note", "TEXT", True, None),
            ("is_active", "BOOLEAN", False, None),
        )
        + TIMESTAMP_COLUMNS,
        indexes=(("ix_broadbands_asset_code", ("asset_code",), True),),
    ),
    "departments": _table_manifest(
        (
            ("name", "VARCHAR(100)", False, None),
            ("is_active", "BOOLEAN", False, None),
        )
        + TIMESTAMP_COLUMNS,
        unique_constraints=(("name",),),
    ),
    "rooms": _table_manifest(
        (
            ("name", "VARCHAR(100)", False, None),
            ("room_type", "VARCHAR(6)", False, None),
            ("is_active", "BOOLEAN", False, None),
        )
        + TIMESTAMP_COLUMNS,
        unique_constraints=(("name",),),
    ),
    "assignments": _table_manifest(
        (
            ("broadband_id", "VARCHAR(36)", False, None),
            ("room_id", "VARCHAR(36)", False, None),
            ("department_id", "VARCHAR(36)", False, None),
            ("line_role", "VARCHAR(7)", False, None),
            ("starts_at", "DATETIME", False, None),
            ("ends_at", "DATETIME", True, None),
            ("purpose", "VARCHAR(200)", True, None),
            ("note", "TEXT", True, None),
        )
        + TIMESTAMP_COLUMNS,
        foreign_keys=(
            (("broadband_id",), "broadbands", ("id",)),
            (("department_id",), "departments", ("id",)),
            (("room_id",), "rooms", ("id",)),
        ),
        indexes=(
            ("ix_assignments_broadband_id", ("broadband_id",), False),
            ("ix_assignments_department_id", ("department_id",), False),
            ("ix_assignments_ends_at", ("ends_at",), False),
            ("ix_assignments_room_id", ("room_id",), False),
            ("ix_assignments_starts_at", ("starts_at",), False),
        ),
    ),
    "transfers": _table_manifest(
        (
            ("old_assignment_id", "VARCHAR(36)", True, None),
            ("new_assignment_id", "VARCHAR(36)", False, None),
            ("reason", "TEXT", False, None),
            ("occurred_at", "DATETIME", False, None),
            ("operator_id", "VARCHAR(36)", False, None),
        )
        + TIMESTAMP_COLUMNS,
        foreign_keys=(
            (("new_assignment_id",), "assignments", ("id",)),
            (("old_assignment_id",), "assignments", ("id",)),
        ),
        indexes=(("ix_transfers_occurred_at", ("occurred_at",), False),),
    ),
    "audit_events": _table_manifest(
        (
            ("action", "VARCHAR(64)", False, None),
            ("entity_type", "VARCHAR(64)", False, None),
            ("entity_id", "VARCHAR(36)", False, None),
            ("actor_id", "VARCHAR(36)", False, None),
            ("metadata_json", "JSON", False, None),
            ("occurred_at", "DATETIME", False, "CURRENT_TIMESTAMP"),
        )
        + TIMESTAMP_COLUMNS,
    ),
    "admins": _table_manifest(
        (
            ("singleton", "INTEGER", False, None),
            ("username", "VARCHAR(64)", False, None),
            ("password_hash", "TEXT", False, None),
            ("totp_secret", "VARCHAR(64)", False, None),
        )
        + TIMESTAMP_COLUMNS,
        unique_constraints=(("singleton",), ("username",)),
    ),
    "broadband_attachments": _table_manifest(
        (
            ("broadband_id", "VARCHAR(36)", False, None),
            ("stored_filename", "VARCHAR(64)", False, None),
            ("display_name", "VARCHAR(255)", False, None),
            ("content_type", "VARCHAR(32)", False, None),
            ("size_bytes", "INTEGER", False, None),
        )
        + TIMESTAMP_COLUMNS,
        unique_constraints=(("stored_filename",),),
        foreign_keys=((("broadband_id",), "broadbands", ("id",)),),
        indexes=(("ix_broadband_attachments_broadband_id", ("broadband_id",), False),),
    ),
}

REVISION_SCHEMA_TABLES = {
    "0001_initial_schema": (
        "assignments",
        "audit_events",
        "broadbands",
        "departments",
        "rooms",
        "transfers",
    ),
    "0002_admin_account": (
        "admins",
        "assignments",
        "audit_events",
        "broadbands",
        "departments",
        "rooms",
        "transfers",
    ),
    "head": (
        "admins",
        "assignments",
        "audit_events",
        "broadband_attachments",
        "broadbands",
        "departments",
        "rooms",
        "transfers",
    ),
}

REVISION_TABLES = {
    revision: {*table_names, "alembic_version"}
    for revision, table_names in REVISION_SCHEMA_TABLES.items()
}

SENTINEL_ROWS = {
    "broadbands": {
        "id": "sentinel-broadband",
        "asset_code": "SENTINEL-BB",
        "account": "sentinel-account",
        "is_active": True,
    },
    "departments": {"id": "sentinel-department", "name": "Sentinel Department", "is_active": True},
    "rooms": {"id": "sentinel-room", "name": "Sentinel Room", "room_type": "LIVE", "is_active": True},
    "assignments": {
        "id": "sentinel-assignment",
        "broadband_id": "sentinel-broadband",
        "room_id": "sentinel-room",
        "department_id": "sentinel-department",
        "line_role": "PRIMARY",
        "starts_at": "2026-07-22 00:00:00",
        "purpose": "sentinel-purpose",
    },
    "transfers": {
        "id": "sentinel-transfer",
        "new_assignment_id": "sentinel-assignment",
        "reason": "sentinel-reason",
        "occurred_at": "2026-07-22 00:01:00",
        "operator_id": "sentinel-operator",
    },
    "audit_events": {
        "id": "sentinel-audit",
        "action": "sentinel.action",
        "entity_type": "broadband",
        "entity_id": "sentinel-broadband",
        "actor_id": "sentinel-operator",
        "metadata_json": '{"sentinel": true}',
    },
    "admins": {
        "id": "sentinel-admin",
        "singleton": 1,
        "username": "sentinel-admin",
        "password_hash": "sentinel-password-hash",
        "totp_secret": "SENTINELTOTPSECRET",
    },
}

SENTINEL_ASSERTIONS = {
    "broadbands": {"id": "sentinel-broadband", "asset_code": "SENTINEL-BB", "account": "sentinel-account"},
    "departments": {"id": "sentinel-department", "name": "Sentinel Department"},
    "rooms": {"id": "sentinel-room", "name": "Sentinel Room", "room_type": "LIVE"},
    "assignments": {"id": "sentinel-assignment", "purpose": "sentinel-purpose"},
    "transfers": {"id": "sentinel-transfer", "reason": "sentinel-reason"},
    "audit_events": {"id": "sentinel-audit", "action": "sentinel.action"},
    "admins": {"id": "sentinel-admin", "username": "sentinel-admin"},
}


def _upgrade_database(database_path: Path, revision: str, monkeypatch: pytest.MonkeyPatch):
    database_url = f"sqlite:///{database_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    get_settings.cache_clear()
    command.upgrade(Config("alembic.ini"), revision)
    return create_engine(database_url)


def _normalize_server_default(default: object) -> str | None:
    if default is None:
        return None
    normalized = str(default).strip()
    if normalized.startswith("(") and normalized.endswith(")"):
        normalized = normalized[1:-1].strip()
    return normalized


def _inspect_table_schema(inspector, table_name: str) -> dict[str, object]:
    return {
        "columns": tuple(
            (
                column["name"],
                str(column["type"]),
                bool(column["nullable"]),
                _normalize_server_default(column["default"]),
            )
            for column in inspector.get_columns(table_name)
        ),
        "primary_key": tuple(inspector.get_pk_constraint(table_name)["constrained_columns"]),
        "unique_constraints": frozenset(
            tuple(constraint["column_names"]) for constraint in inspector.get_unique_constraints(table_name)
        ),
        "foreign_keys": frozenset(
            (
                tuple(foreign_key["constrained_columns"]),
                foreign_key["referred_table"],
                tuple(foreign_key["referred_columns"]),
            )
            for foreign_key in inspector.get_foreign_keys(table_name)
        ),
        "indexes": frozenset(
            (index["name"], tuple(index["column_names"]), bool(index["unique"]))
            for index in inspector.get_indexes(table_name)
        ),
    }


def _insert_stage_sentinels(engine, revision: str) -> None:
    available_tables = set(REVISION_SCHEMA_TABLES[revision])
    with engine.begin() as connection:
        for table_name, values in SENTINEL_ROWS.items():
            if table_name not in available_tables:
                continue
            columns = ", ".join(values)
            placeholders = ", ".join(f":{column}" for column in values)
            connection.execute(text(f"INSERT INTO {table_name} ({columns}) VALUES ({placeholders})"), values)


def _assert_stage_sentinels_survive(engine, revision: str) -> None:
    available_tables = set(REVISION_SCHEMA_TABLES[revision])
    with engine.connect() as connection:
        for table_name, expected in SENTINEL_ASSERTIONS.items():
            if table_name not in available_tables:
                continue
            columns = ", ".join(expected)
            row = connection.execute(
                text(f"SELECT {columns} FROM {table_name} WHERE id = :id"),
                {"id": expected["id"]},
            ).mappings().one()
            assert dict(row) == expected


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
def test_alembic_staged_empty_database_upgrades_match_historical_schema_manifest(
    revision: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    try:
        engine = _upgrade_database(tmp_path / f"{revision}.db", revision, monkeypatch)
        inspector = inspect(engine)
        assert set(inspector.get_table_names()) == REVISION_TABLES[revision]
        for table_name in REVISION_SCHEMA_TABLES[revision]:
            assert _inspect_table_schema(inspector, table_name) == HISTORICAL_SCHEMA[table_name]
    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize("revision", ["0001_initial_schema", "0002_admin_account"])
def test_alembic_upgrades_real_staged_database_without_losing_sentinel_data(
    revision: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    try:
        engine = _upgrade_database(tmp_path / f"upgrade-from-{revision}.db", revision, monkeypatch)
        _insert_stage_sentinels(engine, revision)

        command.upgrade(Config("alembic.ini"), "head")

        _assert_stage_sentinels_survive(engine, revision)
        assert set(inspect(engine).get_table_names()) == REVISION_TABLES["head"]
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0003_broadband_attachments"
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
