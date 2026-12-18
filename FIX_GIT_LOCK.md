# Fix Git Lock File Issue

## Problema
El archivo `.git/index.lock` está bloqueado y no se puede eliminar. Esto ocurre cuando:
- Un proceso git se cuelga
- Permisos de archivo incorrectos
- Problemas de permisos en el sistema de archivos

## Solución 1: Forzar permisos (ejecutar en tu servidor)

```bash
cd /ruta/a/harajuku_webpage

# 1. Verificar el lock
ls -la .git/index.lock

# 2. Forzar permisos de lectura/escritura
chmod 666 .git/index.lock 2>/dev/null || echo "Permission denied"

# 3. Intentar remover
rm -f .git/index.lock

# 4. Verificar
ls -la .git/index.lock 2>&1 || echo "Lock removed successfully"
```

## Solución 2: Recrear el índice git

```bash
cd /ruta/a/harajuku_webpage

# 1. Mover el lock actual (si existe)
mv .git/index.lock /tmp/git-index-lock.bak 2>/dev/null || true

# 2. Crear nuevo índice vacío
touch .git/index

# 3. Ahora git debería funcionar
git status
```

## Solución 3: Usar git con --no-rewrite-refs (alternativa)

```bash
cd /ruta/a/harajuku_webpage

# Agregar archivos sin tocar el lock
GIT_INDEX_FILE=/tmp/git-index.git-add git add .gitignore docker-compose.production.yml \
    .env.production.example .env.local.example init-db.sql init-minio.sh \
    RUNBOOK.md README_PRODUCTION.md README_LOCAL.md changes/ scripts/ \
    PRODUCTION_FILES_SUMMARY.md COMMIT_INSTRUCTIONS.md

# Crear commit especial
GIT_INDEX_FILE=/tmp/git-index.git-add git commit -m "feat: add PostgreSQL and MinIO infrastructure"
```

## Solución 4: Commit manual (último recurso)

```bash
cd /ruta/a/harajuku_webpage

# 1. Ver que archivos necesitas agregar
git status --porcelain | grep "^??"

# 2. Crear el commit manualmente con todos los archivos
git write-tree > /tmp/git-tree

# 3. Crear commit (requiere experiencia avanzada)
# ... (complejidad no recomendada para uso normal)
```

## En tu caso específico (Ubuntu Server)

Como estás en un servidor local con Ubuntu, ejecuta:

```bash
# 1. Matar cualquier proceso zombie
sudo fuser -k .git/index.lock 2>/dev/null || true

# 2. Si no funciona, recrear el índice
rm -f .git/index.lock
cp .git/index .git/index.backup 2>/dev/null || true

# 3. Verificar permisos de .git
sudo chown -R $USER:$USER .git
sudo chmod -R 755 .git

# 4. Intentar commit
git add .gitignore docker-compose.production.yml .env.production.example .env.local.example \
    init-db.sql init-minio.sh RUNBOOK.md README_PRODUCTION.md README_LOCAL.md \
    changes/ scripts/ PRODUCTION_FILES_SUMMARY.md COMMIT_INSTRUCTIONS.md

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

## Nota Importantísima

**NO intentes forzar el commit desde el entorno de Claude/IDE.** Todo el trabajo de git debe hacerse directamente en tu servidor Ubuntu donde los archivos existen físicamente.