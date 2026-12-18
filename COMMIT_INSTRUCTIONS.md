# Instrucciones para Commit de Archivos de Docker

## Paso 1: Resolver Problemas de Lock de Git

Si ves el error `Another git process seems to be running`, ejecuta:

```bash
# Matar procesos git zombies
pkill -9 -f "git"

# Esperar
sleep 3

# Forzar remover locks
rm -f .git/index.lock .git/HEAD.lock

# Verificar que no queden locks
ls -la .git/*.lock 2>&1 || echo "Locks limpios"
```

Si sigue el problema, reinicia el servidor o espera 5 minutos - los locks expiran automáticamente.

## Paso 2: Preparar los archivos

```bash
cd /ruta/a/harajuku_webpage

# Asegúrate de estar en la rama correcta
git checkout feat/docker-postgresql-minio

# Configurar usuario git (si no está configurado)
git config user.email "dev@harajuku.com.mx"
git config user.name "Harajuku Dev"

# Ver los archivos nuevos
git status
```

## Paso 2: Agregar los archivos

```bash
# Agregar solo los archivos de Docker/Postgres/MinIO
git add .gitignore
git add docker-compose.production.yml
git add .env.production.example
git add .env.local.example
git add init-db.sql
git add init-minio.sh
git add RUNBOOK.md
git add README_PRODUCTION.md
git add README_LOCAL.md
git add changes/DOCKER-COMPOSE-CHANGES.md
git add changes/MIGRATION-GUIDE.md
git add scripts/verify-production.sh
git add PRODUCTION_FILES_SUMMARY.md
```

## Paso 3: Commit

```bash
git commit -m "feat: add PostgreSQL and MinIO infrastructure for production

- Add docker-compose.production.yml with db and minio services
- Add init-db.sql for PostgreSQL schema initialization
- Add init-minio.sh for MinIO bucket setup
- Add .env.production.example and .env.local.example
- Add complete RUNBOOK.md for deployment operations
- Add README_LOCAL.md for local server setup
- Add verification script scripts/verify-production.sh
- Update .gitignore for security

Supports:
- External HDD storage via /mnt/disk-hdd
- Healthchecks for all services
- Cloudflare Tunnel integration
- Secure network isolation (db/minio not publicly exposed)"
```

## Paso 4: Commit

```bash
# Agregar archivos
git add .gitignore docker-compose.production.yml \
      .env.production.example .env.local.example \
      init-db.sql init-minio.sh \
      RUNBOOK.md README_PRODUCTION.md README_LOCAL.md \
      changes/ scripts/ PRODUCTION_FILES_SUMMARY.md COMMIT_INSTRUCTIONS.md

# Commit
git commit -m "feat: add PostgreSQL and MinIO infrastructure for production

- Add docker-compose.production.yml with db and minio services
- Add init-db.sql for PostgreSQL schema initialization  
- Add init-minio.sh for MinIO bucket setup
- Add .env.production.example and .env.local.example
- Add complete RUNBOOK.md for deployment operations
- Add README_LOCAL.md for local server setup
- Add verification script scripts/verify-production.sh
- Update .gitignore for security

Supports:
- External HDD storage via /mnt/disk-hdd
- Healthchecks for all services
- Cloudflare Tunnel integration
- Secure network isolation (db/minio not publicly exposed)"
```

## Paso 5: Push (opcional)

```bash
git push -u origin feat/docker-postgresql-minio
```

---

## Archivos Creados (ya existentes en el repo)

| Archivo | Propósito |
|---------|-----------|
|`docker-compose.production.yml`| Configuración Docker con PostgreSQL y MinIO |
| `.env.production.example` | Variables de entorno para producción |
| `.env.local.example` | Variables de entorno para servidor local con HDD |
| `init-db.sql` | Script SQL de inicialización PostgreSQL |
| `init-minio.sh` | Script de inicialización MinIO |
| `RUNBOOK.md` | Guía completa de despliegue |
| `README_PRODUCTION.md` | Documentación resumida |
| `README_LOCAL.md` | Guía específica para servidor local |
| `changes/DOCKER-COMPOSE-CHANGES.md` | Diff de cambios |
| `changes/MIGRATION-GUIDE.md` | Guía paso a paso |
| `scripts/verify-production.sh` | Script de verificación de seguridad |
| `PRODUCTION_FILES_SUMMARY.md` | Resumen de archivos |

---

## Próximos Pasos Manuales

1. Crear `.env` real: `cp .env.local.example .env`
2. Editar contraseñas: `nano .env`
3. Verificar HDD está montado en `/mnt/disk-hdd`
4. Levantar servicios: `docker compose up -d`