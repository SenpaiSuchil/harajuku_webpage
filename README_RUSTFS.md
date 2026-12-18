# Migración a RustFS - Harajuku GDL

**Este documento explica cómo cambiar de MinIO a RustFS como object storage.**

---

## 📋 ¿Por qué RustFS?

- **Open Source** (Apache 2.0)
- **Compatible S3/MinIO SDK** (sin cambios en el código Python)
- **Soporte activo** (a diferencia de MinIO Enterprise)
- **Sin licencia** para uso básico
- **Compatible con Docker**

---

## 🔄 Cambios Requeridos

### 1. Reemplazar docker-compose.yml

**Antes (MinIO):**
```yaml
minio:
  image: minio/minio:latest
  command: server /data --console-address ":9001"
  environment:
    MINIO_ROOT_USER: ${MINIO_ROOT_USER}
    MINIO_ROOT_PASSWORD: ${MINIO_ROOT_PASSWORD}
  volumes:
    - minio_data:/data
```

**Después (RustFS):**
```yaml
rustfs:
  image: rustfs/rustfs:latest
  command:
    - "/rustfs"
    - "serve"
    - "s3"
    - "--addr"
    - ":9000"
    - "--bucket"
    - "${MINIO_BUCKET:-harajuku-public}"
    - "--access-key"
    - "${MINIO_ACCESS_KEY}"
    - "--secret-key"
    - "${MINIO_SECRET_KEY}"
    - "--data"
    - "/data"
    - "--api"
    - "S3V4"
  environment:
    MINIO_BUCKET: ${MINIO_BUCKET:-harajuku-public}
    MINIO_ACCESS_KEY: ${MINIO_ACCESS_KEY}
    MINIO_SECRET_KEY: ${MINIO_SECRET_KEY}
  volumes:
    - /mnt/disk-hdd/harajuku_rustfs:/data
```

### 2. Actualizar .env

**Cambiar:**
```bash
# De este:
MINIO_ENDPOINT=minio:9000

# A este:
MINIO_ENDPOINT=rustfs:9000
```

**Opcional - cambiar credenciales:**
```bash
MINIO_ACCESS_KEY=nuevas_credenciales_rustfs
MINIO_SECRET_KEY=nuevas_credenciales_rustfs_largo
```

---

## 🚀 Pasos de Migración

### Paso 1: Preparar RustFS

```bash
# Crear directorio en disco HDD
sudo mkdir -p /mnt/disk-hdd/harajuku_rustfs
sudo chown -R 1000:1000 /mnt/disk-hdd/harajuku_rustfs

# Detener MinIO
docker compose stop minio

# Eliminar contenedor y volumen
docker compose rm minio
docker volume rm harajuku_minio_data 2>/dev/null || true
```

### Paso 2: Configurar docker-compose

```bash
# Opcion A: Usar el archivo docker-compose.rustfs.yml
docker compose -f docker-compose.yml -f docker-compose.rustfs.yml up -d

# Opcion B: Editar docker-compose.yml y reemplazar el servicio minio
```

### Paso 3: Actualizar variables de entorno

```bash
# Editar .env
nano .env

# Verificar que MINIO_ENDPOINT=rustfs:9000
# Verificar credenciales
```

### Paso 4: Probar

```bash
# Verificar healthcheck
docker compose ps rustfs

# Probar conexión
python3 -c "
from minio import Minio
mc = Minio('rustfs:9000', access_key='${MINIO_ACCESS_KEY}', secret_key='${MINIO_SECRET_KEY}', secure=False)
print('RustFS conectado:', mc.bucket_exists('${MINIO_BUCKET}'))
"
```

### Paso 5: Verificar contenido

```bash
# Si tienes contenido en MinIO, recupéralo antes de eliminarte
# (RustFS no importa datos existentes automáticamente)
```

---

## ⚙️ Configuración Adicional de RustFS

### Habilitar consola web (opcional)

RustFS no tiene consola integrada como MinIO. Para monitoreo:

```yaml
rustfs:
  # ... configuración existente
  ports:
    - "127.0.0.1:9000:9000"  # Solo para healthcheck local
```

### Configuración avanzada

Puedes agregar más flags al comando:

```yaml
command:
  - "/rustfs"
  - "serve"
  - "s3"
  - "--addr"
  - ":9000"
  - "--bucket"
  - "${MINIO_BUCKET}"
  - "--access-key"
  - "${MINIO_ACCESS_KEY}"
  - "--secret-key"
  - "${MINIO_SECRET_KEY}"
  - "--data"
  - "/data"
  - "--api"
  - "S3V4"
  - "--cert-file"
  - "/certs/cert.pem"
  - "--key-file"
  - "/certs/key.pem"
  - "--https-port"
  - "9001"
```

---

## 📊 Comparación: MinIO vs RustFS

| Feature | MinIO | RustFS |
|---------|-------|--------|
| License | AGPL v3 / Enterprise | Apache 2.0 |
| S3 Compatible | Sí | Sí (S3V4) |
| MinIO Client (mc) | Sí | Sí |
| Dashboard web | Sí | No (planificado) |
| Multi-worker | Sí | Sí |
| Soporte oficial | Comercial | Community |

---

## 🆘 Solución de Problemas

### Error: "bucket not found"

```bash
# RustFS crea el bucket automáticamente al primer request
# Si no existe, crea manualmente:
echo '{"bucket":"harajuku-public"}' | curl -X PUT localhost:9000/bucket -d @-
```

### Error: "access denied"

```bash
# Verificar credenciales en .env
cat .env | grep MINIO_

# Reiniciar contenedor
docker compose restart rustfs
```

### Error: Puerto ocupado

```bash
# Verificar que rustfs está escuchando
netstat -tlnp | grep :9000

# Si otro proceso ocupa, cambia puerto en docker-compose
```

---

## 📞 Soporte

- **RustFS GitHub**: https://github.com/rustfs/rustfs
- **Issues**: https://github.com/rustfs/rustfs/issues
- **Documentación**: https://rustfs.com/docs/

---

## ✅ Próximos Pasos

1. [ ] Probar RustFS en staging primero
2. [ ] Verificar que todos los endpoints de media funcionan
3. [ ] Copiar contenido desde el bucket anterior (si es necesario)
4. [ ] Actualizar documentación
5. [ ] Planificar rollback si algo falla