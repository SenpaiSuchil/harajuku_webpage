# Guía de Migración a Producción

## 📋 Resumen de Archivos Creados

| Archivo | Propósito |
|---------|-----------|
| `docker-compose.production.yml` | Configuración completa con PostgreSQL y RustFS (S3-compatible) |
| `.env.production.example` | Variables de entorno para producción |
| `.env.local.example` | Variables de entorno para servidor local con HDD |
| `init-db.sql` | Script SQL para inicializar PostgreSQL |
| `init-minio.sh` | Script para inicializar RustFS bucket |
| `RUNBOOK.md` | Guía completa de despliegue y operación |
| `README_PRODUCTION.md` | Documentación resumida |
| `README_LOCAL.md` | Guía específica para servidor local con HDD |
| `README_RUSTFS.md` | Guía detallada de RustFS |
| `ADMIN_GUIDE.md` | Guía de administración y uploads |
| `seed-initial-data.sql` | Datos iniciales de ejemplo |
| `scripts/verify-production.sh` | Script de verificación de seguridad |
| `scripts/upload-and-register.sh` | Script para subir y registrar contenido |
| `scripts/backup-rustfs.sh` | Script de backup para RustFS |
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

  # Comentarios indicando que db/rustfs deberían estar...
  # pero NO están definidos
```

#### ✅ DESPUÉS (Con PostgreSQL y RustFS)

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
      rustfs:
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
      - /mnt/disk-hdd/harajuku_postgres:/var/lib/postgresql/data
      - ./init-db.sql:/docker-entrypoint-initdb.d/init-db.sql:ro
    healthcheck: {...}
    networks:
      - app_network

  rustfs_perms:        # NUEVO - Corrige permisos
    image: alpine:3.24
    user: root
    network_mode: none
    volumes:
      - /mnt/disk-hdd/harajuku_rustfs:/data
    command: ["sh", "-c", "chown -R 10001:10001 /data"]
    depends_on: []

  rustfs:              # NUEVO (reemplaza minio)
    image: rustfs/rustfs:latest
    container_name: harajuku_rustfs
    environment:
      RUSTFS_ADDRESS: "0.0.0.0:9000"
      RUSTFS_CONSOLE_ENABLE: "true"
      RUSTFS_CONSOLE_ADDRESS: "0.0.0.0:9001"
      RUSTFS_ACCESS_KEY: ${MINIO_ACCESS_KEY}
      RUSTFS_SECRET_KEY: ${MINIO_SECRET_KEY}
      RUSTFS_REGION: us-east-1
    volumes:
      - /mnt/disk-hdd/harajuku_rustfs:/data
    depends_on:
      rustfs_perms:
        condition: service_completed_successfully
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
  rustfs_data:
    name: harajuku_rustfs_data
    driver: local
```

---

## 🛠️ Cómo Aplicar los Cambios

### Paso 1: Preparar permisos en disco HDD

```bash
cd /ruta/al/proyecto/harajuku_webpage

# Crear directorios con UID correcto para RustFS
sudo mkdir -p /mnt/disk-hdd/harajuku_rustfs /mnt/disk-hdd/harajuku_postgres
sudo chown -R 10001:10001 /mnt/disk-hdd/harajuku_rustfs /mnt/disk-hdd/harajuku_postgres
```

### Paso 2: Configurar variables de entorno

```bash
# Copiar ejemplo y editar
cp .env.production.example .env.production

# Generar contraseñas seguras (mínimo 20 caracteres)
openssl rand -base64 32 | cut -c1-30 | passwd --stdin  # POSTGRES_PASSWORD
openssl rand -base64 32 | cut -c1-30 | passwd --stdin  # POSTGRES_ADMIN_PASSWORD
openssl rand -base64 40 | cut -c1-40 | passwd --stdin  # MINIO_SECRET_KEY
```

### Paso 3: Verificar .env.production

Variables críticas que deben estar definidas:
- `POSTGRES_PASSWORD` (mínimo 20 caracteres)
- `POSTGRES_ADMIN_PASSWORD` (mínimo 20 caracteres)
- `MINIO_ACCESS_KEY` (mínimo 20 caracteres)
- `MINIO_SECRET_KEY` (mínimo 30 caracteres)

---

## 🚀 Pasos de Despliegue

```bash
# 1. Levantar infraestructura base
docker compose up -d db rustfs

# 2. Verificar salud
docker compose exec db pg_isready
docker compose exec rustfs curl http://127.0.0.1:9000/health/ready

# 3. Levantar la aplicación web
docker compose up -d web

# 4. Verificar logs
docker compose logs -f web --tail=50

# 5. Probar acceso
curl -I http://localhost:8000
```

---

## 🔐 Seguridad Checklist

- [ ] `.env.production` creado con contraseñas fuertes
- [ ] `.gitignore` actualizado (verifica que .env.production esté incluido)
- [ ] `init-db.sql` presente y con estructura correcta
- [ ] `init-minio.sh` tiene permisos de ejecución
- [ ] Directorios de datos con UID 10001 para RustFS
- [ ] No hay puertos expuestos en db/rustfs
- [ ] Cloudflare Tunnel configurado
- [ ] Healthchecks pasando

---

## 🆘 Solución de Problemas Comunes

### Error: RustFS se reinicia con "Volume not found"

```bash
# CAUSA: Permisos incorrectos - RustFS usa UID 10001
sudo chown -R 10001:10001 /mnt/disk-hdd/harajuku_rustfs

# Reiniciar el stack
docker compose down
docker compose up -d rustfs

# Verificar estado
docker compose logs rustfs --tail=20
```

### Error: RustFS no inicia

```bash
# Verificar los logs
docker compose logs rustfs

# Verificar que las credenciales están definidas en .env
grep -E "MINIO_ACCESS_KEY|MINIO_SECRET_KEY" .env

# Verificar que el directorio de datos existe y tiene permisos
ls -la /mnt/disk-hdd/harajuku_rustfs/
```

### Error: PostgreSQL no conecta

```bash
# Verificar variables de entorno
docker compose exec web env | grep DATABASE_URL

# Reiniciar db
docker compose restart db
```

### Verificar conectividad

```bash
# Test desde web container
docker compose exec web python -c "
import psycopg2
from minio import Minio
print('DB:', psycopg2.connect('${DATABASE_URL}') is not None)
mc = Minio('${MINIO_ENDPOINT}', access_key='${MINIO_ACCESS_KEY}', secret_key='${MINIO_SECRET_KEY}', secure=False)
print('RustFS:', mc.bucket_exists('${MINIO_BUCKET}'))
"
```

### Error: `healthcheck failed` después de reinicio

```bash
# Esperar 30-60 segundos a que servicios estén listos
sleep 60
docker compose ps

# Verificar healthchecks individualmente
docker compose exec db pg_isready
docker compose exec rustfs curl http://127.0.0.1:9000/health/ready
```

---

## 📚 Documentación Relacionada

- `RUNBOOK.md` - Guía completa de despliegue
- `README_PRODUCTION.md` - Documentación resumida
- `ADMIN_GUIDE.md` - Guía de administración y uploads
- `docs/content-schema.md` - Diagrama de base de datos
- `content/repository.py` - Código de acceso a datos
- `seed-initial-data.sql` - Datos iniciales de ejemplo

---

## 📤 Subir Contenido como Admin

```bash
# Usar el script de upload
./scripts/upload-and-register.sh fashion "Coord: Ensayo Otoño" \
  "fashion/otono-2026.jpg" "static/mock/fashion-0.jpg" "Coord de prueba"

# O subir manualmente a RustFS
docker compose exec rustfs mc cp /ruta/local/foto.jpg local/harajuku-public/fashion/nombre.jpg

# Registrar en PostgreSQL
docker compose exec db psql -U harajuku_admin -d harajuku < seed-initial-data.sql
```