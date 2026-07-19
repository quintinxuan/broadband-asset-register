import json
import os
import sqlite3
import time
from pathlib import Path
from zipfile import ZipFile

from app.config import Settings
from app.services.backups import create_backup


def test_backup_copies_sqlite_database_and_attachments_with_manifest(tmp_path: Path) -> None:
    database_path = tmp_path / "data" / "broadband.db"
    database_path.parent.mkdir()
    connection = sqlite3.connect(database_path)
    connection.execute("CREATE TABLE check_data (value TEXT)")
    connection.execute("INSERT INTO check_data VALUES ('preserved')")
    connection.commit()
    connection.close()
    uploads_dir = tmp_path / "uploads"
    uploads_dir.mkdir()
    (uploads_dir / "proof.png").write_bytes(b"attachment-bytes")
    settings = Settings(
        database_url=f"sqlite:///{database_path.as_posix()}",
        uploads_dir=uploads_dir,
        backups_dir=tmp_path / "backups",
    )

    archive_path = create_backup(settings)

    assert archive_path.is_file()
    with ZipFile(archive_path) as archive:
        assert {"database.sqlite3", "uploads-manifest.json", "uploads/proof.png"} <= set(archive.namelist())
        manifest = json.loads(archive.read("uploads-manifest.json"))
        assert manifest["attachments"] == [{"path": "proof.png", "size_bytes": 16}]
        restored_database = tmp_path / "restored.sqlite3"
        restored_database.write_bytes(archive.read("database.sqlite3"))
    restored = sqlite3.connect(restored_database)
    assert restored.execute("SELECT value FROM check_data").fetchone() == ("preserved",)
    restored.close()


def test_backup_prunes_archives_older_than_thirty_days(tmp_path: Path) -> None:
    database_path = tmp_path / "broadband.db"
    sqlite3.connect(database_path).close()
    backups_dir = tmp_path / "backups"
    backups_dir.mkdir()
    expired_archive = backups_dir / "backup-20000101-000000.zip"
    expired_archive.write_bytes(b"old")
    old_timestamp = time.time() - 31 * 24 * 60 * 60
    os.utime(expired_archive, (old_timestamp, old_timestamp))
    settings = Settings(
        database_url=f"sqlite:///{database_path.as_posix()}",
        uploads_dir=tmp_path / "uploads",
        backups_dir=backups_dir,
    )

    create_backup(settings)

    assert not expired_archive.exists()
    assert len(list(backups_dir.glob("backup-*.zip"))) == 1
