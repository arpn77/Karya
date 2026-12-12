"""Thin PyMySQL helpers.

Every query in Karya uses parameter placeholders (%s); values are never
interpolated into SQL strings. Connections are scoped to the Flask request.
"""
from __future__ import annotations

from contextlib import contextmanager

import pymysql
from flask import current_app, g
from pymysql.cursors import DictCursor


def get_db():
    if "db" not in g:
        cfg = current_app.config["MYSQL"]
        g.db = pymysql.connect(
            host=cfg["host"],
            port=cfg["port"],
            user=cfg["user"],
            password=cfg["password"],
            database=cfg["database"],
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=True,
            connect_timeout=5,
        )
    return g.db


def close_db(exception=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_app(app):
    app.teardown_appcontext(close_db)


def query_all(sql: str, params=(), conn=None):
    connection = conn or get_db()
    with connection.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def query_one(sql: str, params=(), conn=None):
    connection = conn or get_db()
    with connection.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def execute(sql: str, params=(), conn=None, commit: bool = True):
    """Run a write statement and commit it unless an explicit transaction is used."""
    connection = conn or get_db()
    with connection.cursor() as cur:
        cur.execute(sql, params)
        last_id = cur.lastrowid
        rowcount = cur.rowcount
    if commit:
        connection.commit()
    return last_id, rowcount


@contextmanager
def transaction():
    """Group multiple writes atomically (projects + members, tasks + deps)."""
    conn = get_db()
    conn.begin()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
