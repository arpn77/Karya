"""Shared pytest fixtures.

Every test runs against a freshly rebuilt MySQL database loaded from
``schema.sql`` so assertions can rely on the demo dataset without tests
leaking state into each other. The application under test points at the
``MYSQL_TEST_DB`` database (never the development one).
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re

import pymysql
import pytest
from pymysql.constants import CLIENT
from pymysql.cursors import DictCursor

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schema.sql"

MYSQL = {
    "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
    "port": int(os.getenv("MYSQL_PORT", "3306")),
    "user": os.getenv("MYSQL_USER", "root"),
    "password": os.getenv("MYSQL_PASSWORD", ""),
}
TEST_DB = os.getenv("MYSQL_TEST_DB", "task_manager_test_db")

if not re.fullmatch(r"[A-Za-z0-9_]+", TEST_DB):
    raise RuntimeError("MYSQL_TEST_DB must contain only letters, digits and underscores.")

TABLES = (
    "users",
    "projects",
    "project_members",
    "tasks",
    "task_dependencies",
    "task_comments",
    "activity_logs",
    "notifications",
)


def connect(database: str | None = None, multi: bool = False):
    return pymysql.connect(
        **MYSQL,
        database=database,
        charset="utf8mb4",
        autocommit=True,
        cursorclass=DictCursor,
        client_flag=CLIENT.MULTI_STATEMENTS if multi else 0,
        connect_timeout=5,
    )


def load_schema() -> None:
    """Recreate the test database and load schema.sql into it."""
    server = connect()
    try:
        with server.cursor() as cur:
            cur.execute(f"DROP DATABASE IF EXISTS `{TEST_DB}`")
            cur.execute(
                f"CREATE DATABASE `{TEST_DB}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
    finally:
        server.close()

    script = SCHEMA_PATH.read_text(encoding="utf-8").replace("task_manager_db", TEST_DB)
    connection = connect(multi=True)
    try:
        with connection.cursor() as cur:
            cur.execute(script)
            while cur.nextset():
                pass
    finally:
        connection.close()


@pytest.fixture(autouse=True)
def database():
    try:
        load_schema()
    except pymysql.err.OperationalError as error:  # pragma: no cover - env failure
        pytest.fail(
            "MySQL is not reachable for the test suite. Start the server and check "
            f"MYSQL_HOST/MYSQL_USER/MYSQL_PASSWORD: {error}"
        )
    yield


@pytest.fixture()
def app(database):
    from karyas import create_app

    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "karya-test-secret",
            "CSRF_ENABLED": False,
            "MYSQL": {**MYSQL, "database": TEST_DB},
        }
    )
    return application


@pytest.fixture()
def client(app):
    return app.test_client()


def sign_in(client, email: str = "demo@karya.app", password: str = "Demo@123"):
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.get_json()
    return response.get_json()["user"]


@pytest.fixture()
def login_as(client):
    def _login(email: str = "demo@karya.app", password: str = "Demo@123"):
        return sign_in(client, email, password)

    return _login


@pytest.fixture()
def duplicate_client(app):
    """A second session for tests that need two signed-in users at once."""
    return app.test_client()


@pytest.fixture()
def db():
    connection = connect(TEST_DB)
    yield connection
    connection.close()


@pytest.fixture()
def snapshot(db):
    def _snapshot() -> dict[str, str]:
        digest: dict[str, str] = {}
        for table in TABLES:
            with db.cursor() as cur:
                cur.execute(f"SELECT * FROM `{table}` ORDER BY id")
                rows = cur.fetchall()
            payload = json.dumps(rows, default=str, sort_keys=True).encode("utf-8")
            digest[table] = hashlib.sha256(payload).hexdigest()
        return digest

    return _snapshot
