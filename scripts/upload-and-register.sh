#!/bin/sh
# Compatibilidad del nombre anterior; ahora usa manifiestos y SQL parametrizado.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

if [ "$#" -lt 1 ] || [ "${1:-}" = "--help" ] || [ "${1:-}" = "-h" ]; then
    cat <<'EOF'
Uso:
  ./scripts/upload-and-register.sh MANIFIESTO.json [opciones]

Ejemplos:
  ./scripts/upload-and-register.sh admin/seeds/demo.json --create-bucket
  ./scripts/upload-and-register.sh admin/incoming/mi-publicacion.json --dry-run
  ./scripts/upload-and-register.sh admin/incoming/mi-publicacion.json --skip-upload

Requiere las dependencias de requirements.txt y las variables documentadas en
ADMIN_RUNBOOK.md. No ejecuta contenedores ni acepta contraseñas como argumentos.
EOF
    exit 0
fi

exec python3 "$ROOT/scripts/publish.py" "$@"
