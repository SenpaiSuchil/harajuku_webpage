#!/bin/bash
# ============================================================================
# Script de Verificación de Seguridad para Producción
# ============================================================================
# Ejecutar este script después del despliegue para verificar:
# 1. Variables de entorno seguras
# 2. Sin puertos expuestos en db/minio
# 3. Conectividad entre servicios
# 4. Estado de salud de contenedores
# ============================================================================

set -e

COLORS={
    RED='\033[0;31m'
    GREEN='\033[0;32m'
    YELLOW='\033[1;33m'
    NC='\033[0m' # No Color
}

ERRORS=0
WARNINGS=0

echo "=========================================="
echo "Verificación de Seguridad - Harajuku GDL"
echo "=========================================="
echo

# ============================================================================
# 1. Verificar .env.production
# ============================================================================
echo "1. Verificando variables de entorno..."
echo "-----------------------------------------"

if [ ! -f .env.production ]; then
    echo -e "${COLORS[RED]}ERROR: .env.production no existe${COLORS[NC]}"
    echo "  Ejecutar: cp .env.production.example .env.production"
    ERRORS=$((ERRORS + 1))
else
    # Verificar contraseñas fuertes
    check_password() {
        local var="$1"
        local name="$2"
        local value="${!var}"

        if [ -z "$value" ] || [ "$value" == "CHANGE_THIS*" ] || [ "$value" == "change_me*" ]; then
            echo -e "${COLORS[RED]}ERROR: $name debe ser cambiado de valor por defecto${COLORS[NC]}"
            ERRORS=$((ERRORS + 1))
        elif [ ${#value} -lt 20 ]; then
            echo -e "${COLORS[RED]}ERROR: $name debe tener al menos 20 caracteres (actual: ${#value})${COLORS[NC]}"
            ERRORS=$((ERRORS + 1))
        else
            echo -e "${COLORS[GREEN]}OK: $name configurado correctamente${COLORS[NC]}"
        fi
    }

    # Cargar variables
    set -a
    source .env.production
    set +a

    check_password "POSTGRES_PASSWORD" "POSTGRES_PASSWORD"
    check_password "POSTGRES_ADMIN_PASSWORD" "POSTGRES_ADMIN_PASSWORD"
    check_password "MINIO_ROOT_PASSWORD" "MINIO_ROOT_PASSWORD"
    check_password "MINIO_SECRET_KEY" "MINIO_SECRET_KEY"
    check_password "MINIO_ACCESS_KEY" "MINIO_ACCESS_KEY"

    # Verificar CONTENT_SOURCE
    if [ "$CONTENT_SOURCE" != "database" ]; then
        echo -e "${COLORS[YELLOW]}WARNING: CONTENT_SOURCE=$CONTENT_SOURCE (recomendado: database)${COLORS[NC]}"
        WARNINGS=$((WARNINGS + 1))
    else
        echo -e "${COLORS[GREEN]}OK: CONTENT_SOURCE=database${COLORS[NC]}"
    fi

    # Verificar FLASK_DEBUG
    if [ "$FLASK_DEBUG" != "0" ]; then
        echo -e "${COLORS[RED]}ERROR: FLASK_DEBUG debe ser 0 en producción${COLORS[NC]}"
        ERRORS=$((ERRORS + 1))
    else
        echo -e "${COLORS[GREEN]}OK: FLASK_DEBUG=0${COLORS[NC]}"
    fi
fi

echo

# ============================================================================
# 2. Verificar puertos expuestos
# ============================================================================
echo "2. Verificando puertos expuestos..."
echo "-----------------------------------------"

if [ -f docker-compose.yml ]; then
    # Verificar si db o minio tienen puertos expuestos
    EXPOSED_DB=$(grep -A 20 "^  db:" docker-compose.yml | grep -c "ports:" || true)
    EXPOSED_MINIO=$(grep -A 20 "^  minio:" docker-compose.yml | grep -c "ports:" || true)

    if [ "$EXPOSED_DB" -gt 0 ]; then
        echo -e "${COLORS[RED]}ERROR: PostgreSQL (db) tiene puertos expuestos${COLORS[NC]}"
        ERRORS=$((ERRORS + 1))
    else
        echo -e "${COLORS[GREEN]}OK: PostgreSQL no tiene puertos expuestos${COLORS[NC]}"
    fi

    if [ "$EXPOSED_MINIO" -gt 0 ]; then
        echo -e "${COLORS[RED]}ERROR: MinIO tiene puertos expuestos${COLORS[NC]}"
        ERRORS=$((ERRORS + 1))
    else
        echo -e "${COLORS[GREEN]}OK: MinIO no tiene puertos expuestos${COLORS[NC]}"
    fi
else
    echo -e "${COLORS[RED]}ERROR: docker-compose.yml no encontrado${COLORS[NC]}"
    ERRORS=$((ERRORS + 1))
fi

echo

# ============================================================================
# 3. Verificar conectividad Docker
# ============================================================================
echo "3. Verificando conectividad de contenedores..."
echo "-----------------------------------------"

if command -v docker &> /dev/null; then
    # Verificar que los contenedores estén corriendo
    for service in web db minio; do
        if docker compose ps "$service" 2>/dev/null | grep -q "Up"; then
            echo -e "${COLORS[GREEN]}OK: $service está corriendo${COLORS[NC]}"
        else
            echo -e "${COLORS[RED]}ERROR: $service no está corriendo${COLORS[NC]}"
            ERRORS=$((ERRORS + 1))
        fi
    done

    # Verificar healthchecks
    echo
    echo "Verificando healthchecks..."

    # PostgreSQL healthcheck
    if docker compose exec db pg_isready -U "${POSTGRES_USER:-harajuku_reader}" -d "${POSTGRES_DB:-harajuku}" &>/dev/null; then
        echo -e "${COLORS[GREEN]}OK: PostgreSQL healthcheck pasó${COLORS[NC]}"
    else
        echo -e "${COLORS[YELLOW]}WARNING: PostgreSQL healthcheck falló o aún no está listo${COLORS[NC]}"
        WARNINGS=$((WARNINGS + 1))
    fi

    # MinIO healthcheck
    if docker compose exec minio mc ready this --insecure &>/dev/null; then
        echo -e "${COLORS[GREEN]}OK: MinIO healthcheck pasó${COLORS[NC]}"
    else
        echo -e "${COLORS[YELLOW]}WARNING: MinIO healthcheck falló o aún no está listo${COLORS[NC]}"
        WARNINGS=$((WARNINGS + 1))
    fi
else
    echo -e "${COLORS[YELLOW]}WARNING: Docker no está disponible en el sistema${COLORS[NC]}"
    WARNINGS=$((WARNINGS + 1))
fi

echo

# ============================================================================
# 4. Verificar scripts de inicialización
# ============================================================================
echo "4. Verificando scripts de inicialización..."
echo "-----------------------------------------"

if [ -f init-db.sql ]; then
    echo -e "${COLORS[GREEN]}OK: init-db.sql existe${COLORS[NC]}"
    if ! grep -q "CREATE TABLE" init-db.sql; then
        echo -e "${COLORS[WARNING]}WARNING: init-db.sql parece vacío${COLORS[NC]}"
    fi
else
    echo -e "${COLORS[RED]}ERROR: init-db.sql no existe${COLORS[NC]}"
    ERRORS=$((ERRORS + 1))
fi

if [ -f init-minio.sh ]; then
    echo -e "${COLORS[GREEN]}OK: init-minio.sh existe${COLORS[NC]}"
    if [ ! -x init-minio.sh ]; then
        echo -e "${COLORS[YELLOW]}WARNING: init-minio.sh no es ejecutable${COLORS[NC]}"
        chmod +x init-minio.sh
        echo "  Corrigiendo permisos..."
    fi
else
    echo -e "${COLORS[RED]}ERROR: init-minio.sh no existe${COLORS[NC]}"
    ERRORS=$((ERRORS + 1))
fi

echo

# ============================================================================
# 5. Verificar .gitignore
# ============================================================================
echo "5. Verificando .gitignore..."
echo "-----------------------------------------"

if [ -f .gitignore ]; then
    if grep -q "\.env\.production" .gitignore; then
        echo -e "${COLORS[GREEN]}OK: .env.production está en .gitignore${COLORS[NC]}"
    else
        echo -e "${COLORS[YELLOW]}WARNING: .env.production NO está en .gitignore${COLORS[NC]}"
        WARNINGS=$((WARNINGS + 1))
    fi
else
    echo -e "${COLORS[RED]}ERROR: .gitignore no existe${COLORS[NC]}"
    ERRORS=$((ERRORS + 1))
fi

echo

# ============================================================================
# Resumen
# ============================================================================
echo "=========================================="
echo "Resumen de Verificación"
echo "=========================================="
echo -e "Errores:   ${COLORS[RED]}$ERRORS${COLORS[NC]}"
echo -e "Advertencias: ${COLORS[YELLOW]}$WARNINGS${COLORS[NC]}"
echo

if [ "$ERRORS" -gt 0 ]; then
    echo -e "${COLORS[RED]}❌ Verificación FALLIDA - Corregir errores antes del despliegue${COLORS[NC]}"
    exit 1
elif [ "$WARNINGS" -gt 0 ]; then
    echo -e "${COLORS[YELLOW]}⚠️  Verificación con advertencias - Revisar recomendaciones${COLORS[NC]}"
    exit 0
else
    echo -e "${COLORS[GREEN]}✅ Verificación PASADA - Listo para producción${COLORS[NC]}"
    exit 0
fi