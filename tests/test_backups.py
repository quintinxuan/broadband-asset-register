import json
import os
import sqlite3
import time
from pathlib import Path
from zipfile import ZipFile

import pytest

from app.config import Settings
from app.services import backups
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
        password_encryption_key="7mUP8goaITwjSd5hykOKULPwvve1Uhmt3_o11f0dJDU=",
    )

    archive_path = create_backup(settings)

    assert archive_path.is_file()
    with ZipFile(archive_path) as archive:
        assert {"database.sqlite3", "uploads-manifest.json", "uploads/proof.png", "recovery.env"} <= set(archive.namelist())
        manifest = json.loads(archive.read("uploads-manifest.json"))
        assert manifest["attachments"] == [{"path": "proof.png", "size_bytes": 16}]
        assert archive.read("recovery.env") == b"PASSWORD_ENCRYPTION_KEY=7mUP8goaITwjSd5hykOKULPwvve1Uhmt3_o11f0dJDU=\n"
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


def test_backup_builds_zip_in_a_temporary_file_before_publishing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    database_path = tmp_path / "broadband.db"
    sqlite3.connect(database_path).close()
    settings = Settings(
        database_url=f"sqlite:///{database_path.as_posix()}",
        uploads_dir=tmp_path / "uploads",
        backups_dir=tmp_path / "backups",
    )
    opened_archives: list[Path] = []

    class RecordingZipFile(ZipFile):
        def __init__(self, file: str | Path, *args: object, **kwargs: object) -> None:
            opened_archives.append(Path(file))
            super().__init__(file, *args, **kwargs)

    monkeypatch.setattr(backups, "ZipFile", RecordingZipFile)

    archive_path = create_backup(settings)

    assert len(opened_archives) == 1
    assert opened_archives[0] != archive_path
    assert opened_archives[0].parent == archive_path.parent
    assert not opened_archives[0].exists()
    assert archive_path.is_file()


def test_backup_failure_does_not_publish_a_partial_archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    database_path = tmp_path / "broadband.db"
    sqlite3.connect(database_path).close()
    backups_dir = tmp_path / "backups"
    settings = Settings(
        database_url=f"sqlite:///{database_path.as_posix()}",
        uploads_dir=tmp_path / "uploads",
        backups_dir=backups_dir,
    )

    class FailingZipFile(ZipFile):
        def writestr(self, *args: object, **kwargs: object) -> None:
            raise RuntimeError("simulated archive write failure")

    monkeypatch.setattr(backups, "ZipFile", FailingZipFile)

    with pytest.raises(RuntimeError, match="simulated archive write failure"):
        create_backup(settings)

    assert not list(backups_dir.glob("backup-*.zip"))
    assert not list(backups_dir.glob("*.tmp"))
