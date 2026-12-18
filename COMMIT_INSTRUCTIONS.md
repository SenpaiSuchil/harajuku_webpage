# Instrucciones para Commit de Archivos de Docker

## Paso 1: Preparar los archivos

```bash
cd /ruta/a/harajuku_webpage

# 1. Verificar rama
git checkout feat/docker-postgresql-minio

# 2. Ver estado
git status
```

## Paso 2: Agregar los archivos

```bash
# Agregar archivos de infraestructura
git add .gitignore 
git add docker-compose.production.yml

# Archivos de entorno
git add .env.production.example .env.local.example

# Scripts de inicialización
git add init-db.sql init-minio.sh

# Documentación
git add RUNBOOK.md README_PRODUCTION.md README_LOCAL.md README_RUSTFS.md

# Scripts y cambios
git add changes/ scripts/ PRODUCTION_FILES_SUMMARY.md
```

## Paso 3: Commit

```bash
git commit -m "feat: add PostgreSQL and RustFS infrastructure for production

- Add docker-compose.production.yml with PostgreSQL and RustFS services
- Add init-db.sql for PostgreSQL schema initialization  
- Add init-minio.sh for MinIO bucket setup (compatible with RustFS)
- Add .env.production.example and .env.local.example
- Add complete RUNBOOK.md for deployment operations
- Add README_LOCAL.md for local server setup
- Add README_RUSTFS.md for RustFS migration guide
- Add verification script scripts/verify-production.sh
- Update .gitignore for security

Supports:
- External HDD storage via /mnt/disk-hdd
- Healthchecks for all services
- Cloudflare Tunnel integration
- Secure network isolation (db/rustfs not publicly exposed)
- RustFS as S3-compatible alternative to MinIO"
```

## Paso 4: Push (opcional)

```bash
git push -u origin feat/docker-postgresql-minio
```

---

## 📋 Documentación Relacionada

| Archivo | Propósito |
|---------|-----------|
|`docker-compose.production.yml`| Configuración Docker con PostgreSQL y RustFS (actualizado) |
| `.env.production.example` | Variables de entorno para producción |
| `.env.local.example` | Variables de entorno para servidor local con HDD |
| `init-db.sql` | Script SQL de inicialización PostgreSQL |
| `init-minio.sh` | Script de inicialización MinIO |
| `RUNBOOK.md` | Guía completa de despliegue |
| `README_PRODUCTION.md` | Documentación resumida |
| `README_LOCAL.md` | Guía específica para servidor local |
| `README_RUSTFS.md` | Guía de migración a RustFS |
| `changes/DOCKER-COMPOSE-CHANGES.md` | Diff de cambios |
| `changes/MIGRATION-GUIDE.md` | Guía paso a paso |
| `scripts/verify-production.sh` | Script de verificación de seguridad |
| `PRODUCTION_FILES_SUMMARY.md` | Resumen de archivos |

---

## 🔄 Cambios Principales: MinIO → RustFS

El archivo `docker-compose.production.yml` ha sido actualizado para usar **RustFS** en lugar de MinIO:

- RustFS es compatible con S3/MinIO SDK (no cambia el código Python)
- No requiere `init-minio.sh` (crea bucket automáticamente)
- Usa el mismo endpoint `MINIO_ENDPOINT=localhost:9000`

Ver `README_RUSTFS.md` para detalles de migración.