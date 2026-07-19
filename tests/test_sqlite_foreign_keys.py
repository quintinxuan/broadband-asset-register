import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import QueuePool

import app.db  # noqa: F401 - registers database connection safeguards


def test_each_sqlite_connection_enforces_foreign_key_constraints() -> None:
    engine = create_engine("sqlite://", poolclass=QueuePool)

    with engine.connect() as connection, engine.connect() as second_connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        assert second_connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        connection.exec_driver_sql("CREATE TABLE parents (id INTEGER PRIMARY KEY)")
        connection.exec_driver_sql(
            "CREATE TABLE children (id INTEGER PRIMARY KEY, parent_id INTEGER REFERENCES parents(id))"
        )

        with pytest.raises(IntegrityError):
            connection.exec_driver_sql("INSERT INTO children (id, parent_id) VALUES (1, 999)")
