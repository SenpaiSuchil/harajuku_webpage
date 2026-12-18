#!/usr/bin/env python3
"""Prepara roles y esquema sin borrar datos ni ejecutar el seed editorial."""

import argparse
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_ROLES = {"harajuku_reader", "harajuku_admin"}


def required_secret(name):
    value = os.environ.get(name, "")
    if len(value) < 20:
        raise RuntimeError(f"{name} debe tener al menos 20 caracteres")
    return value


def prepare_roles(cursor, reader_password, admin_password, current_user):
    from psycopg import sql

    for role, password in (
        ("harajuku_reader", reader_password),
        ("harajuku_admin", admin_password),
    ):
        cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
        operation = "ALTER ROLE" if cursor.fetchone() else "CREATE ROLE"
        # CREATE/ALTER ROLE no aceptan parámetros de servidor para PASSWORD.
        # Literal conserva el quoting seguro sin interpolar la contraseña manualmente.
        cursor.execute(
            sql.SQL("{} {} WITH LOGIN PASSWORD {}").format(
                sql.SQL(operation), sql.Identifier(role), sql.Literal(password)
            )
        )

        if role != current_user:
            cursor.execute(
                sql.SQL(
                    "ALTER ROLE {} WITH INHERIT NOSUPERUSER NOCREATEDB "
                    "NOCREATEROLE NOREPLICATION NOBYPASSRLS"
                ).format(sql.Identifier(role))
            )

    cursor.execute("ALTER ROLE harajuku_reader SET default_transaction_read_only = on")
    cursor.execute("ALTER ROLE harajuku_admin SET default_transaction_read_only = off")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", type=Path, default=ROOT / "init-db.sql")
    args = parser.parse_args()

    maintenance_url = os.environ.get("DATABASE_MAINTENANCE_URL")
    if not maintenance_url:
        parser.error("Define DATABASE_MAINTENANCE_URL; no la incluyas en la línea de comandos")

    reader_password = required_secret("POSTGRES_READER_PASSWORD")
    admin_password = required_secret("POSTGRES_ADMIN_PASSWORD")
    if reader_password == admin_password:
        parser.error("Las contraseñas de lectura y administración deben ser diferentes")
    if not args.schema.is_file():
        parser.error(f"No existe el esquema: {args.schema}")

    try:
        import psycopg
        from psycopg import sql
    except ImportError as exc:
        raise SystemExit("Instala requirements.txt o usa el servicio publisher de Compose") from exc

    schema_sql = args.schema.read_text(encoding="utf-8")
    with psycopg.connect(maintenance_url, connect_timeout=10) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_user, current_database(), rolsuper FROM pg_roles WHERE rolname = current_user")
            current_user, database_name, is_superuser = cursor.fetchone()
            if not is_superuser:
                raise RuntimeError(
                    "DATABASE_MAINTENANCE_URL debe usar temporalmente un rol superusuario; "
                    "no uses DATABASE_ADMIN_URL"
                )

            prepare_roles(cursor, reader_password, admin_password, current_user)
            for role in ("harajuku_reader", "harajuku_admin"):
                cursor.execute(
                    sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                        sql.Identifier(database_name), sql.Identifier(role)
                    )
                )

            cursor.execute(schema_sql)

            # En instalaciones antiguas el único superusuario disponible podía ser
            # el lector. Se degrada al final para poder completar esta misma transacción.
            if current_user in APP_ROLES:
                cursor.execute(
                    sql.SQL("ALTER ROLE {} WITH NOSUPERUSER NOCREATEDB "
                            "NOCREATEROLE NOREPLICATION NOBYPASSRLS").format(
                        sql.Identifier(current_user)
                    )
                )

    print(f"Esquema y roles preparados en la base {database_name}.")
    if current_user in APP_ROLES:
        print(f"El rol {current_user} ya no es superusuario; usa otro rol para futuros bootstraps.")


if __name__ == "__main__":
    main()
