# Harajuku Pals GDL

Archivo editorial público de la comunidad Harajuku Pals en Guadalajara. La aplicación usa Flask y Jinja, sin JavaScript de aplicación, cuentas de usuario ni panel administrativo.

## Arquitectura

```text
Navegador → Cloudflare Tunnel → Flask/Gunicorn
                                  ├── PostgreSQL (solo lectura)
                                  └── MinIO privado (solo lectura)

Las imágenes públicas pasan por Flask mediante /media/<object_key>.
MinIO y PostgreSQL no necesitan una URL pública.
```

El contenido puede obtenerse de dos fuentes seleccionadas por entorno:

- `CONTENT_SOURCE=mock`: usa el contenido original en `content/mocks.py`. Es el valor predeterminado.
- `CONTENT_SOURCE=database`: consulta PostgreSQL. No existe fallback silencioso a mocks si falla.

## Desarrollo local

```bash
python -m venv .venv
source .venv/bin/activate       # En Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Abrir `http://localhost:8000`. Para habilitar el depurador únicamente en desarrollo, usar `FLASK_DEBUG=1`.

## Configuración

Copiar los nombres de variables desde `.env.example` al entorno del servidor o a un archivo `.env` local, que está ignorado por Git. Flask no carga `.env` automáticamente al ejecutar `python app.py`; Docker Compose sí puede sustituir las variables definidas en el entorno.

| Variable | Obligatoria | Uso |
|---|---|---|
| `CONTENT_SOURCE` | No | `mock` o `database`; predeterminado `mock` |
| `CONTENT_PER_PAGE` | No | Elementos por página; predeterminado `6` |
| `DATABASE_URL` | Con base de datos | URL de PostgreSQL para el usuario lector |
| `DATABASE_CONNECT_TIMEOUT` | No | Timeout de conexión en segundos |
| `MINIO_ENDPOINT` | Con MinIO | Servicio interno, por ejemplo `minio:9000`, sin esquema |
| `MINIO_SECURE` | No | `true` si el endpoint interno usa TLS |
| `MINIO_BUCKET` | Con MinIO | Único bucket publicable que Flask puede leer |
| `MINIO_ACCESS_KEY` | Con MinIO | Credencial del servidor con lectura limitada |
| `MINIO_SECRET_KEY` | Con MinIO | Secreto del servidor; nunca llega al navegador |
| `MEDIA_CACHE_MAX_AGE` | No | Caché de medios en segundos; predeterminado `86400` |
| `FLASK_DEBUG` | No | `0` fuera del desarrollo local |
| `PORT` | No | Puerto de Flask; predeterminado `8000` |
| `GUNICORN_WORKERS` | No | Workers del contenedor; Compose usa `2` |
| `GUNICORN_THREADS` | No | Threads por worker; predeterminado `4` |

Las credenciales reales no deben incluirse en Git, plantillas, HTML, CSS ni JavaScript.

## PostgreSQL

El esquema esperado está documentado en [`docs/content-schema.md`](docs/content-schema.md). No se incluyen migraciones ni modelos ORM.

La aplicación crea una conexión por petición, la cierra al terminar y fuerza transacciones de solo lectura. Además, el usuario PostgreSQL configurado en `DATABASE_URL` debe tener únicamente privilegios `SELECT` sobre las tablas públicas. La carga editorial se realiza por separado con otro usuario administrador.

## RustFS (Object Storage S3-Compatible)

- Flask consulta RustFS mediante Docker DNS, por ejemplo `rustfs:9000`.
- `GET/HEAD /media/<object_key>` valida la clave, consulta el bucket y transmite el objeto sin guardarlo en disco.
- El bucket se fija en el servidor; el visitante no puede seleccionar otro.
- Se admiten imágenes AVIF, GIF, JPEG, PNG y WebP, además de PDF para futuras publicaciones.
- SVG, HTML y tipos desconocidos no se sirven.
- Las respuestas incluyen ETag y caché para Cloudflare.
- Las claves deben ser únicas o versionadas. Al reemplazar un archivo, se recomienda cambiar también su clave.
- El acceso de escritura y la consola de RustFS permanecen fuera de esta aplicación.
- La consola solo se expone en localhost al activar `docker-compose.admin.yml`; el acceso desde otra PC se realiza mediante túnel SSH.
- El seed, los manifiestos y los batches SQL se documentan en [ADMIN_RUNBOOK.md](ADMIN_RUNBOOK.md).

## Rutas editoriales preparadas

- Home: hero y artículo destacado.
- Fashion: destacado, filtros, paginación, detalle y relacionados.
- Beauty: entradas, filtros y paginación.
- Snap: destacada, sesiones y paginación.
- Vlog, Recursos, Revista, Modelos, Contacto y Shoplist conservan sus placeholders.

Los filtros y la paginación usan query strings y funcionan sin JavaScript. Los artículos permiten únicamente un subconjunto sanitizado de HTML editorial.

## Pruebas

```bash
python -m unittest discover -s tests -v
```

Las pruebas usan mocks y clientes simulados; no requieren PostgreSQL, MinIO ni Cloudflare. La integración real debe verificarse después en desarrollo/staging con los servicios creados.

## Despliegue

El contenedor usa Gunicorn. Solo `web` debe conectarse a la red del túnel; `db` y `minio` permanecen en la red privada de datos. Cloudflare Tunnel no sustituye las copias de seguridad de PostgreSQL y MinIO ni elimina la necesidad de validar entradas y mantener debug desactivado.
