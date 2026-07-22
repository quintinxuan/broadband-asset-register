"""Recoverable application backups for the SQLite database and uploaded attachments."""

import json
import os
import sqlite3
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from sqlalchemy.engine import make_url

from app.config import Settings

KEEP_DAYS = 30


def _sqlite_database_path(database_url: str) -> Path:
    url = make_url(database_url)
    if not url.drivername.startswith("sqlite") or not url.database or url.database == ":memory:":
        raise ValueError("Backups require a file-based SQLite database")
    return Path(url.database)


def _attachment_manifest(uploads_dir: Path) -> list[dict[str, object]]:
    if not uploads_dir.is_dir():
        return []
    return [
        {"path": attachment.relative_to(uploads_dir).as_posix(), "size_bytes": attachment.stat().st_size}
        for attachment in sorted(uploads_dir.rglob("*"))
        if attachment.is_file()
    ]


def _prune_old_archives(backups_dir: Path) -> None:
    cutoff = time.time() - timedelta(days=KEEP_DAYS).total_seconds()
    for archive in backups_dir.glob("backup-*.zip"):
        if archive.stat().st_mtime < cutoff:
            archive.unlink()


def create_backup(settings: Settings) -> Path:
    """Copy SQLite safely, package the attachments, and retain the latest 30 days."""
    database_path = _sqlite_database_path(settings.database_url)
    if not database_path.is_file():
        raise FileNotFoundError(f"SQLite database does not exist: {database_path}")
    backups_dir = settings.backups_dir
    backups_dir.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix="backup-", suffix=".sqlite3", dir=backups_dir)
    os.close(descriptor)
    temporary_database = Path(temporary_name)
    try:
        source = sqlite3.connect(database_path)
        destination = sqlite3.connect(temporary_database)
        try:
            source.backup(destination)
        finally:
            destination.close()
            source.close()
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        archive_path = backups_dir / f"backup-{timestamp}.zip"
        manifest = {"attachments": _attachment_manifest(settings.uploads_dir)}
        descriptor, temporary_name = tempfile.mkstemp(prefix=".backup-", suffix=".zip.tmp", dir=backups_dir)
        os.close(descriptor)
        temporary_archive = Path(temporary_name)
        try:
            with ZipFile(temporary_archive, "w", compression=ZIP_DEFLATED) as archive:
                archive.write(temporary_database, "database.sqlite3")
                archive.writestr("uploads-manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
                archive.writestr(
                    "recovery.env",
                    f"PASSWORD_ENCRYPTION_KEY={settings.password_encryption_key}\n",
                )
                for attachment in manifest["attachments"]:
                    relative_path = Path(str(attachment["path"]))
                    archive.write(settings.uploads_dir / relative_path, f"uploads/{relative_path.as_posix()}")
            temporary_archive.replace(archive_path)
        except Exception:
            temporary_archive.unlink(missing_ok=True)
            raise
        _prune_old_archives(backups_dir)
        return archive_path
    finally:
        temporary_database.unlink(missing_ok=True)
