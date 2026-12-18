#!/bin/bash
# ============================================================================
# Script de Verificación de Seguridad para Producción
# ============================================================================
# Ejecutar este script después del despliegue para verificar:
# 1. Variables de entorno seguras
# 2. Sin puertos expuestos en db/rustfs
# 3. Conectividad entre servicios
# 4. Estado de salud de contenedores
# ============================================================================

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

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
    echo -e "${RED}ERROR: .env.production no existe${NC}"
    echo "  Ejecutar: cp .env.production.example .env.production"
    ERRORS=$((ERRORS + 1))
else
    # Verificar contraseñas fuertes
    check_password() {
        local var="$1"
        local name="$2"
        local value="${!var}"

        if [ -z "$value" ] || [[ "$value" == "CHANGE_THIS"* ]] || [[ "$value" == "change_me"* ]]; then
            echo -e "${RED}ERROR: $name debe ser cambiado de valor por defecto${NC}"
            ERRORS=$((ERRORS + 1))
        elif [ ${#value} -lt 20 ]; then
            echo -e "${RED}ERROR: $name debe tener al menos 20 caracteres (actual: ${#value})${NC}"
            ERRORS=$((ERRORS + 1))
        else
            echo -e "${GREEN}OK: $name configurado correctamente${NC}"
        fi
    }

    # Cargar variables
    set -a
    source .env.production
    set +a

    check_password "POSTGRES_PASSWORD" "POSTGRES_PASSWORD"
    check_password "POSTGRES_READER_PASSWORD" "POSTGRES_READER_PASSWORD"
    check_password "POSTGRES_ADMIN_PASSWORD" "POSTGRES_ADMIN_PASSWORD"
    check_password "MINIO_SECRET_KEY" "MINIO_SECRET_KEY"
    check_password "MINIO_ACCESS_KEY" "MINIO_ACCESS_KEY"

    # Verificar CONTENT_SOURCE
    if [ "$CONTENT_SOURCE" != "database" ]; then
        echo -e "${YELLOW}WARNING: CONTENT_SOURCE=$CONTENT_SOURCE (recomendado: database)${NC}"
        WARNINGS=$((WARNINGS + 1))
    else
        echo -e "${GREEN}OK: CONTENT_SOURCE=database${NC}"
    fi

    # Verificar FLASK_DEBUG
    if [ "$FLASK_DEBUG" != "0" ]; then
        echo -e "${RED}ERROR: FLASK_DEBUG debe ser 0 en producción${NC}"
        ERRORS=$((ERRORS + 1))
    else
        echo -e "${GREEN}OK: FLASK_DEBUG=0${NC}"
    fi
fi

echo

# ============================================================================
# 2. Verificar puertos expuestos
# ============================================================================
echo "2. Verificando puertos expuestos..."
echo "-----------------------------------------"

if [ -f docker-compose.yml ]; then
    # Verificar si db o rustfs tienen puertos expuestos
    EXPOSED_DB=$(grep -A 20 "^  db:" docker-compose.yml | grep -c "ports:" || true)
    EXPOSED_RUSTFS=$(grep -A 20 "^  rustfs:" docker-compose.yml | grep -c "ports:" || true)

    if [ "$EXPOSED_DB" -gt 0 ]; then
        echo -e "${RED}ERROR: PostgreSQL (db) tiene puertos expuestos${NC}"
        ERRORS=$((ERRORS + 1))
    else
        echo -e "${GREEN}OK: PostgreSQL no tiene puertos expuestos${NC}"
    fi

    if [ "$EXPOSED_RUSTFS" -gt 0 ]; then
        echo -e "${RED}ERROR: RustFS tiene puertos expuestos${NC}"
        ERRORS=$((ERRORS + 1))
    else
        echo -e "${GREEN}OK: RustFS no tiene puertos expuestos${NC}"
    fi
else
    echo -e "${RED}ERROR: docker-compose.yml no encontrado${NC}"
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
    for service in web db rustfs; do
        if docker compose ps "$service" 2>/dev/null | grep -q "Up"; then
            echo -e "${GREEN}OK: $service está corriendo${NC}"
        else
            echo -e "${RED}ERROR: $service no está corriendo${NC}"
            ERRORS=$((ERRORS + 1))
        fi
    done

    # Verificar healthchecks
    echo
    echo "Verificando healthchecks..."

    # PostgreSQL healthcheck
    if docker compose exec db pg_isready -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-harajuku}" &>/dev/null; then
        echo -e "${GREEN}OK: PostgreSQL healthcheck pasó${NC}"
    else
        echo -e "${YELLOW}WARNING: PostgreSQL healthcheck falló o aún no está listo${NC}"
        WARNINGS=$((WARNINGS + 1))
    fi

    # RustFS healthcheck
    if docker compose exec rustfs curl -fsS --connect-timeout 3 http://127.0.0.1:9000/health/ready &>/dev/null; then
        echo -e "${GREEN}OK: RustFS healthcheck pasó${NC}"
    else
        echo -e "${YELLOW}WARNING: RustFS healthcheck falló o aún no está listo${NC}"
        WARNINGS=$((WARNINGS + 1))
    fi
else
    echo -e "${YELLOW}WARNING: Docker no está disponible en el sistema${NC}"
    WARNINGS=$((WARNINGS + 1))
fi

echo

# ============================================================================
# 4. Verificar scripts de inicialización
# ============================================================================
echo "4. Verificando scripts de inicialización..."
echo "-----------------------------------------"

if [ -f init-db.sql ]; then
    echo -e "${GREEN}OK: init-db.sql existe${NC}"
    if ! grep -q "CREATE TABLE" init-db.sql; then
        echo -e "${YELLOW}WARNING: init-db.sql parece vacío${NC}"
    fi
else
    echo -e "${RED}ERROR: init-db.sql no existe${NC}"
    ERRORS=$((ERRORS + 1))
fi

if [ -f init-minio.sh ]; then
    echo -e "${GREEN}OK: init-minio.sh existe${NC}"
    if [ ! -x init-minio.sh ]; then
        echo -e "${YELLOW}WARNING: init-minio.sh no es ejecutable${NC}"
        chmod +x init-minio.sh
        echo "  Corrigiendo permisos..."
    fi
else
    echo -e "${RED}ERROR: init-minio.sh no existe${NC}"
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
        echo -e "${GREEN}OK: .env.production está en .gitignore${NC}"
    else
        echo -e "${YELLOW}WARNING: .env.production NO está en .gitignore${NC}"
        WARNINGS=$((WARNINGS + 1))
    fi
else
    echo -e "${RED}ERROR: .gitignore no existe${NC}"
    ERRORS=$((ERRORS + 1))
fi

echo

# ============================================================================
# Resumen
# ============================================================================
echo "=========================================="
echo "Resumen de Verificación"
echo "=========================================="
echo -e "Errores:   ${RED}$ERRORS${NC}"
echo -e "Advertencias: ${YELLOW}$WARNINGS${NC}"
echo

if [ "$ERRORS" -gt 0 ]; then
    echo -e "${RED}❌ Verificación FALLIDA - Corregir errores antes del despliegue${NC}"
    exit 1
elif [ "$WARNINGS" -gt 0 ]; then
    echo -e "${YELLOW}⚠️  Verificación con advertencias - Revisar recomendaciones${NC}"
    exit 0
else
    echo -e "${GREEN}✅ Verificación PASADA - Listo para producción${NC}"
    exit 0
fi