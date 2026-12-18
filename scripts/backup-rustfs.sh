#!/bin/bash
# ============================================================================
# Script de Backup para RustFS
# ============================================================================
# Backup completo del bucket RustFS
# ============================================================================

BACKUP_DIR="/backups/rustfs"
DATE=$(date +%Y%m%d_%H%M%S)

mkdir -p $BACKUP_DIR

# Verificar que RustFS está disponible
if ! docker compose ps rustfs 2>/dev/null | grep -q "Up"; then
    echo "ERROR: RustFS no está corriendo"
    exit 1
fi

# Listar objetos y descargar a directorio temporal
TEMP_DIR="/tmp/rustfs_backup_$DATE"
mkdir -p $TEMP_DIR

echo "Iniciando backup de RustFS..."

# Usar mc para mirror
docker compose exec rustfs mc mirror --overwrite local/harajuku-public $TEMP_DIR

# Comprimir
tar -czf $BACKUP_DIR/bucket_$DATE.tar.gz -C /tmp $TEMP_DIR
rm -rf $TEMP_DIR

# Mantener solo últimos 7 días
find $BACKUP_DIR -name "bucket_*.tar.gz" -mtime +7 -delete

echo "Backup completado: $BACKUP_DIR/bucket_$DATE.tar.gz"
ls -lh $BACKUP_DIR/bucket_$DATE.tar.gz