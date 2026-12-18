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
    - "s3"
    - "--address"
    - ":9000"
    - "/data"
  environment:
    ACCESS_KEY_ID: ${MINIO_ACCESS_KEY}
    SECRET_ACCESS_KEY: ${MINIO_SECRET_KEY}
    BUCKET: ${MINIO_BUCKET:-harajuku-public}
```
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
sudo chown -R 10001:10001 /mnt/disk-hdd/harajuku_rustfs

# Verificar que el directorio existe
ls -la /mnt/disk-hdd/harajuku_rustfs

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

### Error: "unexpected argument '--bucket' found"

Este es el error más común. RustFS tiene una sintaxis diferente a MinIO.

**Solución:**
```bash
# Verifica los logs
docker compose logs rustfs --tail=20

# Si ves un error de parsing, actualiza docker-compose.yml:
# - Cambia el comando a usar variables de entorno en lugar de flags
```

### Error: RustFS se reinicia constantemente

```bash
# 1. Ver logs completos
docker compose logs rustfs --tail=50

# 2. Verificar variables de entorno
docker compose exec rustfs env | grep -E "ACCESS|SECRET|BUCKET"

# 3. Verificar que el directorio de datos existe
docker compose exec rustfs ls -la /data

# 4. Probar el comando manualmente deteniendo el contenedor
docker compose stop rustfs
docker compose rm rustfs
```

### Error: "bucket not found"

```bash
# RustFS crea el bucket automáticamente al primer request
# Si no existe, verifica los logs
docker compose logs rustfs
```

### Error: "access denied"

```bash
# Verificar credenciales en .env
cat .env | grep -E "MINIO_ACCESS_KEY|MINIO_SECRET_KEY"

# Asegúrate de que ambas variables están definidas
# Reiniciar contenedor
docker compose restart rustfs
```

### Error: Puerto ocupado

```bash
# Verificar que rustfs está escuchando
netstat -tlnp | grep :9000

# Si otro proceso ocupa, cambia puerto en docker-compose
```

### ❌ Rollback a MinIO (si RustFS falla)

```bash
# 1. Detener rustfs
docker compose stop rustfs
docker compose rm rustfs

# 2. Usar la configuración anterior de MinIO
# (Restaurar el archivo docker-compose.yml anterior o usar el backup)

# 3. Levantar MinIO
docker compose up -d minio

# 4. Verificar
docker compose logs minio --tail=20
```

---

## 📤 Subir contenido como administrador

El flujo vigente utiliza `scripts/publish.py`, manifiestos JSON y SQL parametrizado. El acceso a la consola y a PostgreSQL se habilita únicamente en localhost mediante `docker-compose.admin.yml`.

Consulta [ADMIN_RUNBOOK.md](ADMIN_RUNBOOK.md) para el seed, las cargas reales y los batches SQL. El bucket permanece privado; no uses `mc policy set download` ni rutas del host dentro del contenedor RustFS.

Validación del seed sin conectarse a servicios:

```bash
docker compose -f docker-compose.yml -f docker-compose.admin.yml \
  run --rm --no-deps publisher admin/seeds/demo.json --dry-run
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

---

## ⚠️ NOTA: RustFS Sintaxis Actualizada

Si ves el error:
```
[FATAL] Command parse failed: error: unexpected argument '-- --bucket' found
```

**Actualización reciente del docker-compose.production.yml:**
- Se cambió de flags a variables de entorno
- Command simplificado a: `["s3", "--address", ":9000", "/data"]`
- Variables de entorno: `ACCESS_KEY_ID`, `SECRET_ACCESS_KEY`, `BUCKET`

**Verifica que tienes la última versión de docker-compose.production.yml.**