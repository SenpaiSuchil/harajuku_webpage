# Guía de Migración a Producción

## 📋 Resumen de Archivos Creados

| Archivo | Propósito |
|---------|-----------|
| `docker-compose.production.yml` | Configuración completa con PostgreSQL y MinIO |
| `.env.production.example` | Variables de entorno para producción |
| `init-db.sql` | Script SQL para inicializar PostgreSQL |
| `init-minio.sh` | Script para inicializar MinIO bucket |
| `RUNBOOK.md` | Guía completa de despliegue y operación |
| `README_PRODUCTION.md` | Documentación resumida |
| `scripts/verify-production.sh` | Script de verificación de seguridad |
| `changes/DOCKER-COMPOSE-CHANGES.md` | Diff de cambios en docker-compose |

---

## 🔄 Comparación Visual: Antes vs Después

### Archivo: docker-compose.yml

#### ❌ ANTES (Mock only - local development)

```yaml
version: '3.8'

services:
  web:
    build: .
    container_name: harajuku_app
    ports:
      - "127.0.0.1:8000:8000"
    environment:
      CONTENT_SOURCE: ${CONTENT_SOURCE:-mock}
      DATABASE_URL: ${DATABASE_URL:-}
      # ... otras variables
    restart: unless-stopped

  # Comentarios indicando que db/minio deberían estar...
  # pero NO están definidos
```

#### ✅ DESPUÉS (Con PostgreSQL y MinIO)

```yaml
version: '3.8'

services:
  web:
    build: .
    container_name: harajuku_app
    ports:
      - "127.0.0.1:8000:8000"  # Solo localhost para Cloudflare Tunnel
    environment:
      CONTENT_SOURCE: ${CONTENT_SOURCE:-database}
      DATABASE_URL: ${DATABASE_URL}
      # ... variables completas
    restart: unless-stopped
    depends_on:
      db:
        condition: service_healthy
      minio:
        condition: service_healthy
    networks:
      - app_network
    deploy:
      resources:
        limits:
          memory: 512M
          cpus: '0.5'

  db:                    # NUEVO
    image: postgres:15-alpine
    container_name: harajuku_db
    environment:
      POSTGRES_DB: ${POSTGRES_DB:-harajuku}
      POSTGRES_USER: ${POSTGRES_USER:-harajuku_reader}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - db_data:/var/lib/postgresql/data
      - ./init-db.sql:/docker-entrypoint-initdb.d/init-db.sql:ro
    healthcheck: {...}
    networks:
      - app_network

  minio:                 # NUEVO
    image: minio/minio:latest
    container_name: harajuku_minio
    command: server /data --console-address ":9001"
    environment:
      MINIO_ROOT_USER: ${MINIO_ROOT_USER}
      MINIO_ROOT_PASSWORD: ${MINIO_ROOT_PASSWORD}
    volumes:
      - minio_data:/data
      - ./init-minio.sh:/init-minio.sh:ro
    healthcheck: {...}
    networks:
      - app_network

networks:
  app_network:
    driver: bridge
    name: harajuku_app_network
    internal: false

volumes:
  db_data:
    name: harajuku_db_data
    driver: local
  minio_data:
    name: harajuku_minio_data
    driver: local
```

---

## 🛠️ Cómo Aplicar los Cambios

### Opción 1: Reemplazar el archivo (recomendado)

```bash
cd /ruta/al/proyecto/harajuku_webpage

# 1. Backup del archivo actual
cp docker-compose.yml docker-compose.yml.backup

# 2. Reemplazar con el archivo de producción
cp docker-compose.production.yml docker-compose.yml

# 3. Verificar que se copió correctamente
diff docker-compose.yml.backup docker-compose.yml
```

### Opción 2: Editar manualmente

1. Abrir `docker-compose.yml` en tu editor
2. Añadir al final del archivo `services:`:

```yaml
  db:
    image: postgres:15-alpine
    container_name: harajuku_db
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${POSTGRES_DB:-harajuku}
      POSTGRES_USER: ${POSTGRES_USER:-harajuku_reader}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - db_data:/var/lib/postgresql/data
      - ./init-db.sql:/docker-entrypoint-initdb.d/init-db.sql:ro
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 30s
    networks:
      - app_network

  minio:
    image: minio/minio:latest
    container_name: harajuku_minio
    restart: unless-stopped
    command: server /data --console-address ":9001"
    environment:
      MINIO_ROOT_USER: ${MINIO_ROOT_USER}
      MINIO_ROOT_PASSWORD: ${MINIO_ROOT_PASSWORD}
    volumes:
      - minio_data:/data
      - ./init-minio.sh:/init-minio.sh:ro
    entrypoint: ["/bin/sh", "-c"]
    command: ["sh -c 'chmod +x /init-minio.sh && /init-minio.sh && minio server /data --console-address :9001'"]
    healthcheck:
      test: ["CMD", "mc", "ready", "this", "--insecure"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 30s
    networks:
      - app_network
```

3. Añadir al final del archivo:

```yaml
networks:
  app_network:
    driver: bridge
    name: harajuku_app_network
    internal: false

volumes:
  db_data:
    name: harajuku_db_data
    driver: local
  minio_data:
    name: harajuku_minio_data
    driver: local
```

---

## 📝 Variables de Entorno Necesarias

### Crear `.env.production`:

```bash
cp .env.production.example .env.production
```

### Variables obligatorias:

| Variable | Descripción | Ejemplo |
|----------|-------------|---------|
| `POSTGRES_PASSWORD` | Password PostgreSQL reader | `Abcdefghijklmn012345` |
| `POSTGRES_ADMIN_PASSWORD` | Password admin PostgreSQL | `AdminpassABCdefg12345` |
| `MINIO_ROOT_USER` | Usuario root MinIO | `admin` |
| `MINIO_ROOT_PASSWORD` | Password root MinIO | `Miniopassword123456` |
| `MINIO_ACCESS_KEY` | Access key Flask | `harajuku-flask-key01` |
| `MINIO_SECRET_KEY` | Secret key Flask | `SuperSecretKeyFl4k123456789012345` |

---

## ✅ Verificación Post-Despliegue

Ejecutar el script de verificación:

```bash
./scripts/verify-production.sh
```

---

## 🔒 Seguridad Checklist

- [ ] `.env.production` creado con contraseñas fuertes
- [ ] `.gitignore` actualizado (verifica que .env.production esté incluido)
- [ ] `init-db.sql` presente y con estructura correcta
- [ ] `init-minio.sh` tiene permisos de ejecución
- [ ] No hay puertos expuestos en db/minio
- [ ] Cloudflare Tunnel configurado
- [ ] Healthchecks pasando

---

## 🆘 Solución de Problemas Comunes

### Error: `minio: command not found` en init-minio.sh

```bash
# Verificar que mc está instalado en la imagen minio
# Usar imagen official sin custom entrypoint o instalar mc en init
```

### Error: `Database url already in use` al reiniciar

```bash
docker compose down -v
docker compose up -d
```

### Error: `healthcheck failed` después de reinicio

```bash
# Esperar 30-60 segundos a que servicios estén listos
sleep 60
docker compose ps
```

---

## 📚 Documentación Relacionada

- `RUNBOOK.md` - Guía completa de despliegue
- `README_PRODUCTION.md` - Documentación resumida
- `docs/content-schema.md` - Diagrama de base de datos
- `content/repository.py` - Código de acceso a datos