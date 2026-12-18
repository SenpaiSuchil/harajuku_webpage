# Cambios Necesarios al docker-compose.yml

## Archivo Base: docker-compose.yml (actual)

El archivo `docker-compose.yml` actual solo define el servicio `web`. Para añadir PostgreSQL y RustFS (Object Storage S3-Compatible), hay dos opciones:

### Opción 1: Reemplazar el archivo (recomendado para producción)

```bash
# Renombrar el archivo existente
mv docker-compose.yml docker-compose.local.yml

# Crear el nuevo archivo para producción
cp docker-compose.production.yml docker-compose.yml
```

### Opción 2: Usar Docker Compose con múltiples archivos

```bash
# Mantener el archivo existente como override
docker compose -f docker-compose.yml -f docker-compose.production.yml up -d
```

---

## Diferencias Clave

| Concepto | docker-compose.yml (actual) | docker-compose.production.yml (nuevo) |
|----------|------------------------------|----------------------------------------|
| Servicios | Solo `web` | `web`, `db`, `rustfs` |
| Red | No definida | `app_network` privada |
| Puertos db/rustfs | N/A | Sin exposición pública |
| Volúmenes | Ninguno | `db_data`, `rustfs_data` |
| Healthchecks | Ninguno | Definidos para db y rustfs |
| Scripts de init | Ninguno | `init-db.sql`, `init-minio.sh` |

---

## Cambios Específicos al docker-compose.yml

### Reemplazar la sección services completa

```diff
 services:
   web:
     build: .
     container_name: harajuku_app
     ports:
-      # Acceso local opcional. Cloudflare Tunnel debe usar la red Docker.
-      - "127.0.0.1:8000:8000"
     environment:
       CONTENT_SOURCE: ${CONTENT_SOURCE:-mock}
       CONTENT_PER_PAGE: ${CONTENT_PER_PAGE:-6}
       DATABASE_URL: ${DATABASE_URL:-}
       DATABASE_CONNECT_TIMEOUT: ${DATABASE_CONNECT_TIMEOUT:-5}
       MINIO_ENDPOINT: ${MINIO_ENDPOINT:-rustfs:9000}
       MINIO_SECURE: ${MINIO_SECURE:-false}
       MINIO_BUCKET: ${MINIO_BUCKET:-harajuku-public}
       MINIO_ACCESS_KEY: ${MINIO_ACCESS_KEY:-}
       MINIO_SECRET_KEY: ${MINIO_SECRET_KEY:-}
       MINIO_CONNECT_TIMEOUT: ${MINIO_CONNECT_TIMEOUT:-5}
       MEDIA_CACHE_MAX_AGE: ${MEDIA_CACHE_MAX_AGE:-86400}
       FLASK_DEBUG: "0"
       GUNICORN_WORKERS: ${GUNICORN_WORKERS:-2}
       GUNICORN_THREADS: ${GUNICORN_THREADS:-4}
     restart: unless-stopped
+   depends_on:
+     db:
+       condition: service_healthy
+     rustfs:
+       condition: service_healthy
+   networks:
+     - app_network
+   deploy:
+     resources:
+       limits:
+         memory: 512M
+         cpus: '0.5'
+
+  db:
+    image: postgres:15-alpine
+    container_name: harajuku_db
+    restart: unless-stopped
+    environment:
+      POSTGRES_DB: ${POSTGRES_DB:-harajuku}
+      POSTGRES_USER: ${POSTGRES_USER:-harajuku_reader}
+      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
+    volumes:
+      - /mnt/disk-hdd/harajuku_postgres:/var/lib/postgresql/data
+      - ./init-db.sql:/docker-entrypoint-initdb.d/init-db.sql:ro
+    healthcheck:
+      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
+      interval: 10s
+      timeout: 5s
+      retries: 5
+      start_period: 30s
+    networks:
+      - app_network
+
+  rustfs_perms:
+    image: alpine:3.24
+    user: root
+    network_mode: none
+    volumes:
+      - /mnt/disk-hdd/harajuku_rustfs:/data
+    command: ["sh", "-c", "chown -R 10001:10001 /data"]
+
+  rustfs:
+    image: rustfs/rustfs:latest
+    container_name: harajuku_rustfs
+    restart: unless-stopped
+    depends_on:
+      rustfs_perms:
+        condition: service_completed_successfully
+    environment:
+      RUSTFS_VOLUMES: /data
+      RUSTFS_ADDRESS: "0.0.0.0:9000"
+      RUSTFS_CONSOLE_ENABLE: "true"
+      RUSTFS_CONSOLE_ADDRESS: "0.0.0.0:9001"
+      RUSTFS_ACCESS_KEY: ${MINIO_ACCESS_KEY}
+      RUSTFS_SECRET_KEY: ${MINIO_SECRET_KEY}
+      RUSTFS_REGION: us-east-1
+      RUSTFS_OBS_LOGGER_LEVEL: info
+      RUSTFS_HEALTH_ENDPOINT_ENABLE: "true"
+    volumes:
+      - /mnt/disk-hdd/harajuku_rustfs:/data
+    healthcheck:
+      test:
+        - CMD
+        - sh
+        - -ec
+        - curl -fsS --connect-timeout 3 --max-time 5 http://127.0.0.1:9000/health/ready
+      interval: 30s
+      timeout: 10s
+      retries: 3
+      start_period: 40s
+    networks:
+      app_network:
+        aliases:
+          - minio
+
-  # PostgreSQL y RustFS se definen en la infraestructura local, sin puertos
-  # públicos. web debe compartir su red privada de datos para usar db/minio.
+ networks:
+   app_network:
+     driver: bridge
+     name: harajuku_app_network
+     internal: false

+volumes:
+  db_data:
+    name: harajuku_db_data
+    driver: local
+  rustfs_data:
+    name: harajuku_rustfs_data
+    driver: local
+```

---

## Pasos para Aplicar los Cambios

1. **Crear el archivo .env.production real**
   ```bash
   cp .env.production.example .env.production
   ```

2. **Editar .env.production con contraseñas seguras**
   ```bash
   nano .env.production
   ```

3. **Crear directorios en disco HDD con permisos correctos**
   ```bash
   sudo mkdir -p /mnt/disk-hdd/harajuku_rustfs /mnt/disk-hdd/harajuku_postgres
   sudo chown -R 10001:10001 /mnt/disk-hdd/harajuku_rustfs /mnt/disk-hdd/harajuku_postgres
   ```

4. **Hacer backup del docker-compose actual**
   ```bash
   cp docker-compose.yml docker-compose.yml.backup
   ```

5. **Reemplazar o añadir los servicios**
   ```bash
   # Opción A: Reemplazar completamente
   cp docker-compose.production.yml docker-compose.yml

   # Opción B: Editar el archivo existente y añadir los servicios
   ```

6. **Crear los scripts de inicialización**
   ```bash
   # Los archivos init-db.sql e init-minio.sh ya están creados
   ```

7. **Inicializar PostgreSQL con el script SQL**
   ```bash
   # El script se ejecuta automáticamente al iniciar el contenedor db
   ```

8. **Levantar los servicios**
   ```bash
   docker compose down
   docker compose up -d
   ```

---

## Nota sobre Puerto 8000

En el archivo original, el puerto 8000 solo está expuesto en `127.0.0.1:8000:8000` para Cloudflare Tunnel. En producción, Cloudflare Tunnel conecta vía Docker network, por lo que:

- **Local/Desarrollo:** Mantener acceso localhost para pruebas
- **Producción:** Cloudflare Tunnel conecta directamente al contenedor

Para mantener compatibilidad, el docker-compose.production.yml incluye el puerto localhost. Si deseas removerlo en producción:

```yaml
ports: []
```

---

## ⚠️ Importante: Permisos de RustFS

RustFS ejecuta como usuario `rustfs` con UID `10001`. Es **crítico** que el directorio de datos tenga los permisos correctos:

```bash
# ❌ Esto NO funciona:
sudo chown -R 1000:1000 /mnt/disk-hdd/harajuku_rustfs

# ✅ Esto SÍ funciona:
sudo chown -R 10001:10001 /mnt/disk-hdd/harajuku_rustfs
```

Si ves el error `Volume not found`, es casi seguro un problema de permisos.

---

## 🔄 Cambios del README_RUSTFS.md

El archivo `README_RUSTFS.md` describe la migración desde MinIO a RustFS y contiene información detallada sobre:

- Configuración del command en docker-compose
- Variables de entorno para RustFS
- Solución de problemas comunes
- Scripts de backup y upload