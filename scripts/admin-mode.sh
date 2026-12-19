#!/bin/sh
# Activa o desactiva el modo admin en el servidor (ejecutar desde la raíz del repo).
#
#   sh scripts/admin-mode.sh on      # panel web + puertos de db/RustFS en 127.0.0.1
#   sh scripts/admin-mode.sh off     # apaga el panel y cierra esos puertos
#   sh scripts/admin-mode.sh status  # muestra si está activo
#
# El sitio público (web) no se toca. db y rustfs se recrean unos segundos al cambiar
# de modo; los datos están en /mnt/disk-hdd y no se borran.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

ADMIN="docker compose -f docker-compose.yml -f docker-compose.admin.yml"
PORT=$(grep -E '^ADMIN_PANEL_PORT=' .env 2>/dev/null | cut -d= -f2 || true)
PORT=${PORT:-8100}

case "${1:-status}" in
    on)
        $ADMIN up -d --build db rustfs admin
        echo
        echo "Modo admin ACTIVO. Desde tu PC abre el túnel (deja la terminal abierta):"
        echo "  ssh -N -L ${PORT}:127.0.0.1:${PORT} -L 19001:127.0.0.1:9001 -L 15432:127.0.0.1:15432 usuario@IP_DEL_SERVIDOR"
        echo "Panel:          http://127.0.0.1:${PORT}"
        echo "Consola RustFS: http://127.0.0.1:19001"
        ;;
    off)
        $ADMIN rm -s -f admin
        docker compose up -d db rustfs
        echo "Modo admin APAGADO: sin panel y sin puertos de db/RustFS."
        ;;
    status)
        if docker compose ps --status running --services 2>/dev/null | grep -qx admin \
           || docker ps --format '{{.Names}}' | grep -qx harajuku_admin; then
            echo "Modo admin: ACTIVO (panel en 127.0.0.1:${PORT} del servidor)"
        else
            echo "Modo admin: APAGADO"
        fi
        docker ps --filter name=harajuku_ --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
        ;;
    *)
        echo "Uso: sh scripts/admin-mode.sh on|off|status" >&2
        exit 2
        ;;
esac
