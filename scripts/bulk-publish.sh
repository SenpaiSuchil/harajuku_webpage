#!/bin/sh
# Publica uno o varios manifiestos a RustFS + PostgreSQL usando el contenedor
# `publisher` (docker-compose.admin.yml). Ejecutar en el servidor, desde la raíz
# del repo, con db y rustfs ya levantados.
#
# Por seguridad, sin --apply solo hace --dry-run. Con --apply valida TODOS los
# manifiestos primero y solo si todos pasan los publica uno por uno.
#
# Uso:
#   ./scripts/bulk-publish.sh                                  # dry-run de admin/incoming/*/manifest.json
#   ./scripts/bulk-publish.sh --apply --create-bucket          # publica todos los lotes
#   ./scripts/bulk-publish.sh admin/incoming/lote-enero/manifest.json --apply
#   ./scripts/bulk-publish.sh admin/seeds/demo.json --apply --create-bucket --overwrite
#
# Cualquier otra opción (--create-bucket, --overwrite, --skip-upload,
# --upload-only) se pasa tal cual a scripts/publish.py.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

APPLY=0
FLAGS=""
MANIFESTS=""
for arg in "$@"; do
    case "$arg" in
        --apply) APPLY=1 ;;
        -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
        --dry-run) ;;  # es el comportamiento por defecto
        --*) FLAGS="$FLAGS $arg" ;;
        *)
            # El contenedor monta el repo en /workspace: la ruta debe ser relativa a él.
            case "$arg" in
                /*) arg=${arg#"$ROOT"/} ;;
                ./*) arg=${arg#./} ;;
            esac
            if [ ! -f "$arg" ]; then echo "No existe el manifiesto: $arg" >&2; exit 2; fi
            case "$arg" in /*) echo "El manifiesto debe estar dentro del repo: $arg" >&2; exit 2 ;; esac
            MANIFESTS="$MANIFESTS $arg"
            ;;
    esac
done

if [ -z "$MANIFESTS" ]; then
    for m in admin/incoming/*/manifest.json; do
        [ -f "$m" ] && MANIFESTS="$MANIFESTS $m"
    done
fi
if [ -z "$MANIFESTS" ]; then
    echo "No hay manifiestos. Genera uno con: python3 scripts/make_manifest.py build admin/incoming/<lote>" >&2
    exit 1
fi

run_publisher() {
    # shellcheck disable=SC2086
    docker compose -f docker-compose.yml -f docker-compose.admin.yml \
        run --rm --no-deps -T publisher "$@"
}

echo "== Validando (dry-run) =="
for m in $MANIFESTS; do
    echo "-- $m"
    run_publisher "$m" --dry-run
done

if [ "$APPLY" -ne 1 ]; then
    echo
    echo "Todo válido. Repite con --apply para subir imágenes y escribir en PostgreSQL."
    exit 0
fi

echo
echo "== Publicando =="
ok=0
for m in $MANIFESTS; do
    echo "-- $m"
    # shellcheck disable=SC2086
    if run_publisher "$m" $FLAGS; then
        ok=$((ok + 1))
    else
        echo "FALLÓ $m (su transacción SQL se revirtió). Corrige y vuelve a ejecutar: es repetible." >&2
        exit 1
    fi
done
echo "Publicados $ok manifiesto(s)."
