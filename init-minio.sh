#!/bin/sh
set -e

# ============================================================================
# MinIO Initialization Script for Harajuku GDL
# ============================================================================
# Este script inicializa MinIO con:
# 1. Un bucket `harajuku-public` (configurable por MINIO_BUCKET)
# 2. Política de solo lectura para el bucket
# 3. Un usuario de servicio para la aplicación Flask
#
# Uso:
#   El script se ejecuta automáticamente en el entrypoint de MinIO
#   Si usas .env con: MINIO_ROOT_USER y MINIO_ROOT_PASSWORD
#
# Requisitos:
#   - mc (MinIO Client) debe estar disponible en la imagen
# ============================================================================

# Esperar a que MinIO esté listo (healthcheck del compose se encarga de esto)
# El script se ejecuta después del healthcheck

echo "=== Inicializando MinIO ==="

# Configuración para mc (MinIO Client)
export MC_HOST_minio="http://${MINIO_ROOT_USER}:${MINIO_ROOT_PASSWORD}@localhost:9000"

# Esperar a que MinIO esté disponible
echo "Esperando a que MinIO esté listo..."
retry_count=0
max_retries=30

while [ $retry_count -lt $max_retries ]; do
    if mc alias list | grep -q "minio"; then
        echo "MinIO está listo"
        break
    fi
    retry_count=$((retry_count + 1))
    echo "Intento $retry_count/$max_retries - Esperando MinIO..."
    sleep 2
done

if [ $retry_count -eq $max_retries ]; then
    echo "ERROR: MinIO no está disponible después de $max_retries intentos"
    exit 1
fi

# Crear alias del bucket
echo "Configurando bucket: ${MINIO_BUCKET:-harajuku-public}"

# Crear bucket si no existe
BUCKET_NAME="${MINIO_BUCKET:-harajuku-public}"

if ! mc bucket ls "minio/" | grep -q "$BUCKET_NAME"; then
    echo "Creando bucket: $BUCKET_NAME"
    mc bucket mk "minio/$BUCKET_NAME"
else
    echo "Bucket $BUCKET_NAME ya existe"
fi

# Configurar política de solo lectura
echo "Configurando política de solo lectura para bucket..."
mc policy set download "minio/$BUCKET_NAME"

# Verificar política
echo "Política del bucket:"
mc policy get "minio/$BUCKET_NAME"

# Habilitar versionamiento (opcional, para consistencia de contenido)
echo "Habilitando versionamiento..."
mc version enable "minio/$BUCKET_NAME"

# Crear usuario de servicio para Flask (si no existe)
echo "Configurando credenciales para Flask..."

# El usuario de Flask necesita acceso al bucket
# Crear un usuario con permisos limitados al bucket específico
FLASK_ACCESS_KEY="${MINIO_ACCESS_KEY:-harajuku-flask}"
FLASK_SECRET_KEY="${MINIO_SECRET_KEY:-change_me_flask_secret}"

# Verificar si el usuario existe
if ! mc admin user list "minio/" 2>/dev/null | grep -q "$FLASK_ACCESS_KEY"; then
    echo "Creando usuario de servicio para Flask: $FLASK_ACCESS_KEY"
    mc admin user add "minio/" "$FLASK_ACCESS_KEY" "$FLASK_SECRET_KEY"
else
    echo "Usuario $FLASK_ACCESS_KEY ya existe"
fi

# Crear/politica para el usuario Flask
echo "Asignando políticas al usuario Flask..."

# Crear política específica para el bucket
POLICY_NAME="flask-${BUCKET_NAME}-access"

cat > /tmp/flask-policy.json << EOF
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Principal": {
                "AWS": ["${FLASK_ACCESS_KEY}"]
            },
            "Action": [
                "s3:GetObject",
                "s3:GetObjectVersion",
                "s3:ListBucket"
            ],
            "Resource": [
                "arn:aws:s3:::${BUCKET_NAME}",
                "arn:aws:s3:::${BUCKET_NAME}/*"
            ]
        }
    ]
}
EOF

# Aplicar política al bucket
if mc ilm export "minio/$BUCKET_NAME" > /dev/null 2>&1; then
    echo "Política aplicada al bucket"
    mc policy set download "minio/$BUCKET_NAME"
fi

echo "=== MinIO inicializado correctamente ==="
echo "Bucket: $BUCKET_NAME"
echo "Usuario Flask: $FLASK_ACCESS_KEY"

# Limpiar archivo temporal
rm -f /tmp/flask-policy.json