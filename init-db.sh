#!/bin/sh
# Ejecutado una sola vez por la imagen oficial de PostgreSQL en un PGDATA nuevo.
set -eu

: "${POSTGRES_DB:?POSTGRES_DB es obligatorio}"
: "${POSTGRES_USER:?POSTGRES_USER es obligatorio}"
: "${POSTGRES_READER_PASSWORD:?Define POSTGRES_READER_PASSWORD}"
: "${POSTGRES_ADMIN_PASSWORD:?Define POSTGRES_ADMIN_PASSWORD}"

if [ "$POSTGRES_READER_PASSWORD" = "$POSTGRES_ADMIN_PASSWORD" ]; then
    echo "Las contraseñas de lectura y administración deben ser diferentes." >&2
    exit 1
fi

# psql :'variable' delimita correctamente las contraseñas; no se interpolan en SQL.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    --set=reader_password="$POSTGRES_READER_PASSWORD" \
    --set=admin_password="$POSTGRES_ADMIN_PASSWORD" <<'SQL'
SELECT 'CREATE ROLE harajuku_reader'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'harajuku_reader') \gexec
ALTER ROLE harajuku_reader WITH LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOREPLICATION NOBYPASSRLS PASSWORD :'reader_password';

SELECT 'CREATE ROLE harajuku_admin'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'harajuku_admin') \gexec
ALTER ROLE harajuku_admin WITH LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOREPLICATION NOBYPASSRLS PASSWORD :'admin_password';

ALTER ROLE harajuku_reader SET default_transaction_read_only = on;
ALTER ROLE harajuku_admin SET default_transaction_read_only = off;

SELECT format('GRANT CONNECT ON DATABASE %I TO harajuku_reader', current_database()) \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO harajuku_admin', current_database()) \gexec
SQL
