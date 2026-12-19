#!/bin/sh
# Repara el error «FATAL: role "postgres" does not exist».
#
# Causa: la imagen oficial de PostgreSQL crea POSTGRES_USER SOLO la primera vez
# que encuentra un PGDATA vacío. /mnt/disk-hdd/harajuku_postgres se inicializó
# antes con docker-compose.rustfs.yml, cuyo POSTGRES_USER por defecto era
# harajuku_reader. Ese directorio conserva aquel superusuario y los scripts de
# docker-entrypoint-initdb.d no vuelven a ejecutarse, así que «postgres» nunca
# se crea aunque .env diga POSTGRES_USER=postgres.
#
# Este script NO borra datos. Entra por el socket local del contenedor (trust en
# la imagen oficial), encuentra un superusuario existente y crea/actualiza el rol
# POSTGRES_USER con POSTGRES_PASSWORD como superusuario. Opcionalmente ejecuta
# scripts/bootstrap_db.py para crear roles editoriales, esquema y permisos.
#
# Uso (en el servidor, desde la raíz del repo, con `db` levantado):
#   ./scripts/fix-postgres-role.sh                 # detecta el superusuario actual
#   ./scripts/fix-postgres-role.sh harajuku_reader # o indícalo explícitamente
#   ./scripts/fix-postgres-role.sh --bootstrap     # además aplica roles + esquema
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

BOOTSTRAP=0
CANDIDATE=""
for arg in "$@"; do
    case "$arg" in
        --bootstrap) BOOTSTRAP=1 ;;
        -h|--help) sed -n '2,21p' "$0"; exit 0 ;;
        -*) echo "Opción desconocida: $arg" >&2; exit 2 ;;
        *) CANDIDATE="$arg" ;;
    esac
done

if ! docker compose ps --status running --services 2>/dev/null | grep -qx db; then
    echo "El servicio db no está corriendo. Ejecuta: docker compose up -d db" >&2
    exit 1
fi

# Todo lo siguiente corre DENTRO del contenedor db, usando sus variables de entorno.
docker compose exec -T db sh -s -- "$CANDIDATE" <<'INNER'
set -eu
: "${POSTGRES_USER:?}" "${POSTGRES_PASSWORD:?}" "${POSTGRES_DB:?}"
export PGPASSWORD="$POSTGRES_PASSWORD"   # por si local ya no es trust

found=""
for role in "$1" "$POSTGRES_USER" harajuku_reader harajuku_admin harajuku postgres root; do
    [ -n "$role" ] || continue
    is_super=$(psql -X -U "$role" -d postgres -tAc \
        "SELECT rolsuper FROM pg_roles WHERE rolname = current_user" 2>/dev/null || true)
    if [ "$is_super" = "t" ]; then found="$role"; break; fi
done

if [ -z "$found" ]; then
    echo "No encontré un superusuario accesible por el socket local." >&2
    echo "Lista los roles con: docker compose exec db psql -U <rol> -d postgres -c '\\du'" >&2
    echo "y vuelve a ejecutar indicando el rol: ./scripts/fix-postgres-role.sh <rol>" >&2
    exit 1
fi
echo "Superusuario existente: $found"

psql -X -v ON_ERROR_STOP=1 -U "$found" -d postgres \
    --set=target="$POSTGRES_USER" --set=pw="$POSTGRES_PASSWORD" --set=db="$POSTGRES_DB" <<'SQL'
SELECT format('CREATE ROLE %I', :'target')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'target') \gexec
ALTER ROLE :"target" WITH SUPERUSER LOGIN CREATEDB CREATEROLE PASSWORD :'pw';
SELECT format('CREATE DATABASE %I OWNER %I', :'db', :'target')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db') \gexec
SQL

echo "Rol $POSTGRES_USER listo (superusuario, contraseña = POSTGRES_PASSWORD)."
echo "Roles actuales:"
psql -X -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
  "SELECT rolname, rolsuper, rolcanlogin FROM pg_roles WHERE rolname !~ '^pg_' ORDER BY 1"
INNER

if [ "$BOOTSTRAP" -eq 1 ]; then
    echo "Ejecutando bootstrap de roles y esquema (no borra filas)..."
    docker compose -f docker-compose.yml -f docker-compose.admin.yml \
        run --rm --no-deps --entrypoint python publisher scripts/bootstrap_db.py
else
    cat <<'EOF'

Siguiente paso (crea harajuku_reader/harajuku_admin, esquema y permisos; si
harajuku_reader era superusuario, lo degrada):
  ./scripts/fix-postgres-role.sh --bootstrap
o bien:
  docker compose -f docker-compose.yml -f docker-compose.admin.yml \
    run --rm --no-deps --entrypoint python publisher scripts/bootstrap_db.py
EOF
fi
