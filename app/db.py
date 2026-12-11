"""MySQL access: one connection per request, opened the first time it is used.

The driver is PyMySQL, which is pure Python, so there is nothing to compile on
macOS. Every query goes through the four helpers at the bottom; nothing else in
the project touches a cursor directly.
"""
from contextlib import contextmanager

import pymysql
from flask import current_app, g


def get_db():
    """Return this request's connection, opening it on first use."""
    if "db" not in g:
        cfg = current_app.config
        g.db = pymysql.connect(
            host=cfg["DB_HOST"],
            port=cfg["DB_PORT"],
            user=cfg["DB_USER"],
            password=cfg["DB_PASSWORD"],
            database=cfg["DB_NAME"],
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
        )
    return g.db


def close_db(exc=None):
    """Close the connection at the end of the request, even after an error."""
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_app(app):
    app.teardown_appcontext(close_db)


def query_all(sql, params=None):
    """Every row as a dict."""
    with get_db().cursor() as cursor:
        cursor.execute(sql, params or ())
        return cursor.fetchall()


def query_one(sql, params=None):
    """First row as a dict, or None."""
    with get_db().cursor() as cursor:
        cursor.execute(sql, params or ())
        return cursor.fetchone()


def execute(sql, params=None, commit=True):
    """Run a write. Returns the new id on INSERT, else the affected row count."""
    connection = get_db()
    with connection.cursor() as cursor:
        cursor.execute(sql, params or ())
        new_id = cursor.lastrowid
        row_count = cursor.rowcount
    if commit:
        connection.commit()
    return new_id or row_count


@contextmanager
def transaction():
    """Two or more writes that must land together (registration, payments).

        with transaction() as cursor:
            cursor.execute("UPDATE section SET ... WHERE section_id = %s", (sid,))
            cursor.execute("INSERT INTO registration ...", (...))
    """
    connection = get_db()
    cursor = connection.cursor()
    try:
        yield cursor
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
