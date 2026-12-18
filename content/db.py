"""Small PostgreSQL adapter with request-scoped, read-only connections."""

from flask import current_app, g

from .errors import ContentError


def get_connection():
    if "content_db" not in g:
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise ContentError("psycopg is required when CONTENT_SOURCE=database") from exc

        g.content_db = psycopg.connect(
            current_app.config["DATABASE_URL"],
            autocommit=True,
            connect_timeout=current_app.config["DATABASE_CONNECT_TIMEOUT"],
            options="-c default_transaction_read_only=on",
            row_factory=dict_row,
        )
    return g.content_db


def close_connection(_error=None):
    connection = g.pop("content_db", None)
    if connection is not None:
        connection.close()


def init_app(app):
    app.teardown_appcontext(close_connection)


def fetch_all(query, params=None):
    try:
        with get_connection().cursor() as cursor:
            cursor.execute(query, params or {})
            return cursor.fetchall()
    except Exception as exc:
        current_app.logger.exception("PostgreSQL content query failed")
        raise ContentError("PostgreSQL content query failed") from exc


def fetch_one(query, params=None):
    try:
        with get_connection().cursor() as cursor:
            cursor.execute(query, params or {})
            return cursor.fetchone()
    except Exception as exc:
        current_app.logger.exception("PostgreSQL content query failed")
        raise ContentError("PostgreSQL content query failed") from exc
