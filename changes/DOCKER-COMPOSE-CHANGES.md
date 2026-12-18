# Cambios Necesarios al docker-compose.yml

## Archivo Base: docker-compose.yml (actual)

El archivo `docker-compose.yml` actual solo define el servicio `web`. Para añadir PostgreSQL y MinIO, hay dos opciones:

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
| Servicios | Solo `web` | `web`, `db`, `minio` |
| Red | No definida | `app_network` privada |
| Puertos db/minio | N/A | Sin exposición pública |
| Volúmenes | Ninguno | `db_data`, `minio_data` |
| Healthchecks | Ninguno | Definidos para db y minio |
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
       MINIO_ENDPOINT: ${MINIO_ENDPOINT:-minio:9000}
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
+     minio:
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
+      - db_data:/var/lib/postgresql/data
+      - ./init-db.sql:/docker-entrypoint-initdb.d/init-db.sql:ro
+    healthcheck:
+      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
+      interval: 10s
+      timeout: 5s
+      retries: 5
+      start_period: 30s
+    networks:
+      - app_network
+    deploy:
+      resources:
+        limits:
+          memory: 256M
+          cpus: '0.25'
+
+  minio:
+    image: minio/minio:latest
+    container_name: harajuku_minio
+    restart: unless-stopped
+    command: server /data --console-address ":9001"
+    environment:
+      MINIO_ROOT_USER: ${MINIO_ROOT_USER}
+      MINIO_ROOT_PASSWORD: ${MINIO_ROOT_PASSWORD}
+    volumes:
+      - minio_data:/data
+      - ./init-minio.sh:/init-minio.sh:ro
+    entrypoint: ["/bin/sh", "-c"]
+    command: ["sh -c 'chmod +x /init-minio.sh && /init-minio.sh && minio server /data --console-address :9001'"]
+    healthcheck:
+      test: ["CMD", "mc", "ready", "this", "--insecure"]
+      interval: 10s
+      timeout: 5s
+      retries: 5
+      start_period: 30s
+    networks:
+      - app_network
+    deploy:
+      resources:
+        limits:
+          memory: 256M
+          cpus: '0.25'

-  # PostgreSQL y MinIO se definen en la infraestructura local, sin puertos
-  # públicos. web debe compartir su red privada de datos para usar db/minio.
+ networks:
+   app_network:
+     driver: bridge
+     name: harajuku_app_network
+     internal: false
+
+volumes:
+  db_data:
+    name: harajuku_db_data
+    driver: local
+  minio_data:
+    name: harajuku_minio_data
+    driver: local
```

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

3. **Hacer backup del docker-compose actual**
   ```bash
   cp docker-compose.yml docker-compose.yml.backup
   ```

4. **Reemplazar o añadir los servicios**
   ```bash
   # Opción A: Reemplazar completamente
   cp docker-compose.production.yml docker-compose.yml

   # Opción B: Editar el archivo existente y añadir los servicios
   ```

5. **Crear los scripts de inicialización**
   ```bash
   # Los archivos init-db.sql e init-minio.sh ya están creados
   ```

6. **Inicializar PostgreSQL con el script SQL**
   ```bash
   # El script se ejecuta automáticamente al iniciar el contenedor db
   ```

7. **Levantar los servicios**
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