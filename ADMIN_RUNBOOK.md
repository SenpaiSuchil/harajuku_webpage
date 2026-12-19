# Runbook de administración de contenido

Guía para desarrollo/pruebas en `dev`. No expone PostgreSQL ni RustFS a Internet y no utiliza la aplicación pública para escribir contenido.

## Despliegue en el servidor (qué Compose ejecutar)

Solo hay **un** Compose de producción: `docker-compose.yml` (web + PostgreSQL + RustFS). `docker-compose.admin.yml` es un override opcional que se suma con `-f` para administrar (sección 3); nunca se ejecuta solo. Los antiguos `docker-compose.rustfs.yml` y `docker-compose-base.yml` se eliminaron: compartían `/mnt/disk-hdd/...` y los mismos nombres de contenedor, y fueron la causa del error de la sección 0.

Primera vez, en el servidor y desde la raíz del repo:

```bash
git pull
sudo mkdir -p /mnt/disk-hdd/harajuku_postgres /mnt/disk-hdd/harajuku_rustfs   # disco montado antes
cp .env.local.example .env          # y rellena los CHANGE_* (sección 1)
docker compose config -q            # valida sintaxis y variables obligatorias
docker compose up -d --build
docker compose ps                   # db y rustfs deben quedar «healthy»; rustfs_perms «exited (0)»
docker compose logs --tail=100 web
curl -I http://192.168.0.231:8000/  # o el valor de WEB_BIND_ADDRESS
```

Si `docker compose ps` muestra contenedores creados con los Compose antiguos, recréalos (los datos están en el disco, no se borran): `docker compose up -d --build --force-recreate --remove-orphans`. **No uses `docker compose down -v`.**

Actualizar tras un cambio de código:

```bash
git pull
docker compose up -d --build web
```

Cloudflare Tunnel (`cloudflared`) corre en el host como servicio systemd y debe apuntar a `http://<WEB_BIND_ADDRESS>:8000` (ver `README_PRODUCTION.md`). Si `WEB_BIND_ADDRESS` no es una IP del servidor, `web` no arranca.

## 0. Error «role "postgres" does not exist»

`/mnt/disk-hdd/harajuku_postgres` se inicializó antes con el antiguo `docker-compose.rustfs.yml` (ya eliminado), cuyo superusuario por defecto era `harajuku_reader`. PostgreSQL solo crea `POSTGRES_USER` en un `PGDATA` vacío, así que `postgres` nunca existió. Repáralo sin borrar datos:

```bash
docker compose up -d db rustfs
sh scripts/fix-postgres-role.sh --bootstrap
```

Crea `postgres` como superusuario con `POSTGRES_PASSWORD`, y `bootstrap_db.py` crea `harajuku_reader`/`harajuku_admin`, aplica el esquema y quita el superusuario a `harajuku_reader`. Para `psql` dentro del contenedor usa siempre `-U`: sin él, psql intenta el rol `root`.

## 1. Archivos y credenciales

1. Copia `.env.local.example` a `.env` en el servidor.
2. Genera tres contraseñas PostgreSQL diferentes con `openssl rand -hex 32` y una clave secreta RustFS diferente.
3. Sustituye las contraseñas también dentro de `DATABASE_URL`, `DATABASE_ADMIN_URL` y `DATABASE_MAINTENANCE_URL`. Usa hex o codifica caracteres especiales para URL.
4. Mantén `.env` fuera de Git. Flask usa solamente `DATABASE_URL`; los procesos administrativos usan las otras URLs.

Roles resultantes:

| Rol | Uso | Permisos |
|---|---|---|
| `postgres` | Bootstrap inicial/reparación | Superusuario temporal |
| `harajuku_reader` | Flask | `SELECT` y transacciones read-only |
| `harajuku_admin` | Seeds y publicaciones | Escritura editorial, sin superusuario |

## 2. Preparar el esquema

### Instalación nueva y vacía

`init-db.sh` crea los roles y `init-db.sql` crea el esquema cuando la imagen PostgreSQL encuentra un `PGDATA` nuevo:

```bash
docker compose up -d db rustfs
docker compose ps
docker compose logs --tail=100 db
```

El Compose nuevo configura SCRAM para conexiones de red en una inicialización nueva. El socket local se conserva para el inicializador oficial. **No borres un volumen existente para provocar este proceso.**

### Base ya inicializada

Los archivos de `docker-entrypoint-initdb.d` no vuelven a ejecutarse. Primero haz un backup usando las credenciales actuales del contenedor:

```bash
mkdir -p backups
docker compose exec -T db sh -lc \
  'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
  > "backups/harajuku-before-bootstrap.sql"
```

Después, con `DATABASE_MAINTENANCE_URL` apuntando a un rol que todavía sea superusuario:

```bash
docker compose -f docker-compose.yml -f docker-compose.admin.yml \
  run --rm --no-deps --entrypoint python publisher scripts/bootstrap_db.py
```

El bootstrap no borra filas. Actualiza las contraseñas de los dos roles editoriales, aplica el esquema y revoca privilegios excesivos. Si el único superusuario disponible era `harajuku_reader`, lo degrada al final; los siguientes bootstraps requieren otro rol de mantenimiento.

**Instalaciones antiguas con `trust`:** cambiar `POSTGRES_INITDB_ARGS` no modifica un `pg_hba.conf` ya existente. Antes de habilitar el puerto administrativo de PostgreSQL, revisa `pg_hba_file_rules`, sustituye las reglas `trust` por `scram-sha-256` y comprueba todas las conexiones. No reinicies la autenticación sin backup y URLs verificadas.

## 3. Modo admin y panel web (forma recomendada de cargar contenido)

El panel web (`admin_panel/`) permite crear, editar y eliminar entradas de Fashion/Beauty, sesiones Snap, el hero de la portada y fotos, subiendo las imágenes desde el navegador de tu PC. No hace falta copiar nada al servidor.

- Solo existe mientras el modo admin está activo (contenedor `harajuku_admin`, definido en `docker-compose.admin.yml`).
- Escucha solo en `127.0.0.1:8100` **del servidor**: se llega únicamente por túnel SSH. No pasa por Cloudflare ni queda en Internet.
- Pide `ADMIN_PANEL_PASSWORD` (mínimo 12 caracteres; agrégala a `.env`, p. ej. `openssl rand -hex 16`). Usa el rol `harajuku_admin`; el sitio público sigue siendo de solo lectura.
- Crea el bucket privado la primera vez que subes una imagen. Las claves son `fashion/<slug>/<sha256>.jpg`, `beauty/…`, `snap/<slug>/…` y `hero/…`.
- Al reemplazar una portada o eliminar una entrada, sesión o imagen del hero, la imagen anterior se borra del bucket si ya nadie la usa. La página **Fotos** lista todo y permite borrar cualquier imagen.

**1. Encender** (en el servidor, por SSH):

```bash
cd /ruta/al/repo && git pull
sh scripts/admin-mode.sh on
```

**2. Abrir el túnel** desde tu PC (PowerShell o terminal; deja la ventana abierta):

```bash
ssh -N -L 8100:127.0.0.1:8100 -L 19001:127.0.0.1:9001 -L 15432:127.0.0.1:15432 tu_usuario@IP_DEL_SERVIDOR
```

**3. Usar** el panel en `http://127.0.0.1:8100` desde el navegador de tu PC. Escribe los textos normalmente: una línea en blanco separa párrafos y `## ` al inicio de una línea crea un subtítulo. Desmarca «Publicado» para guardar un borrador.

**4. Apagar** al terminar (cierra el panel y los puertos), y luego cierra el túnel con Ctrl+C:

```bash
sh scripts/admin-mode.sh off
```

`sh scripts/admin-mode.sh status` dice si está encendido. El sitio público no se reinicia; `db` y `rustfs` se recrean unos segundos al cambiar de modo.

Nota: Snap guarda una portada y el número de fotos por sesión (el esquema actual no tiene galería).

### Colaboradores (`/colaboradores`)

La página pública muestra una tarjeta por persona: foto cuadrada, nombre, roles, lugar, reseña corta y redes sociales, con filtros por rol (Modelos, Fotografía, Redacción, Maquillaje, Estilismo, Diseño, Marcas). La antigua `/models` redirige a `/colaboradores?role=model`.

- Se administran en la pestaña **Colaboradores** del panel. En redes basta con escribir `@usuario`; el panel arma el enlace. Solo se aceptan enlaces `http(s)`.
- La tabla `contributors` se define en `init-db.sql` (bloque `-- BEGIN contributors`). En una base ya existente **no hace falta ejecutar nada**: el panel la crea, con permiso de lectura para el sitio, la primera vez que se abre tras `admin-mode.sh on`. Mientras no exista, la página pública se ve vacía en lugar de dar error.
- Desmarca «Visible en el sitio» para ocultar a alguien sin borrarle; «Orden» controla quién va primero.
- Cada persona tiene su perfil en `/colaboradores/<slug>` con la lista de entradas y sesiones Snap en las que aparece.

**Créditos enlazados.** En el formulario de una entrada, cada fila de «Créditos» permite elegir a una persona del directorio (rol + persona) o escribir nombre y enlace para alguien que no está. Las sesiones Snap solo aceptan personas del directorio. Los enlaces se guardan en `entry_contributors` y `snap_contributors`:

- En el artículo y en la tarjeta de Snap, el nombre enlaza al perfil. Si la persona está oculta, aparece su nombre sin enlace.
- Eliminar una entrada o sesión borra solo sus créditos. Eliminar a una persona la quita de todos sus créditos (el panel avisa cuántos); para conservarlos, ocúltala en lugar de borrarla.
- Los créditos escritos a mano siguen en la columna `credits` de cada entrada y no aparecen en ningún perfil.
- Publica solo con el permiso de cada persona: nombre, foto y redes son datos personales.

### Toggle manual (lo que hace `admin-mode.sh`)

El “toggle” es el archivo override; el Compose normal permanece privado.

Activar en el servidor:

```bash
docker compose -f docker-compose.yml -f docker-compose.admin.yml up -d --build db rustfs admin
docker compose ps
```

Esto publica, solo en `127.0.0.1` del servidor:

- Panel admin: `8100`.
- PostgreSQL: `15432`.
- API RustFS: `9000`.
- Consola RustFS: `9001`.

Desactivar y volver a la configuración sin esos puertos (primero quita el panel: el Compose normal no lo conoce y lo dejaría encendido):

```bash
docker compose -f docker-compose.yml -f docker-compose.admin.yml rm -s -f admin
docker compose up -d db rustfs
docker compose ps
```

Con el override activo, cualquier comando `-f docker-compose.admin.yml` (también `publisher`) exige `ADMIN_PANEL_PASSWORD` en `.env`.

No cambies `ADMIN_BIND_ADDRESS` a `0.0.0.0`. Para trabajar desde tu PC, mantén esta terminal SSH abierta:

```bash
ssh -N \
  -L 15432:127.0.0.1:15432 \
  -L 19000:127.0.0.1:9000 \
  -L 19001:127.0.0.1:9001 \
  tu_usuario@IP_DEL_SERVIDOR
```

En Windows PowerShell puede escribirse en una sola línea. Después:

- Consola: `http://127.0.0.1:19001`.
- Server Configuration de la consola: `http://127.0.0.1:19000`.
- Login: `MINIO_ACCESS_KEY` y `MINIO_SECRET_KEY` del servidor.
- PostgreSQL desde PC: host `127.0.0.1`, puerto `15432`, base `harajuku`.

Terminal PostgreSQL en el servidor, con prompt de contraseña:

```bash
docker compose exec db psql -U harajuku_admin -d harajuku -W
```

Nunca ejecutes `mc policy set download`: el bucket debe continuar privado.

## 4. Cargar el seed de demostración

El seed crea 12 objetos `seed/...`, seis entradas, tres sesiones Snap y tres imágenes del hero. Reemplaza los slots 1–3 del hero y los slugs `*-demo` o documentados en `admin/seeds/demo.json`; no ejecutes el seed sobre contenido real con esos mismos slugs.

Validar sin conectarse a servicios:

```bash
docker compose -f docker-compose.yml -f docker-compose.admin.yml \
  run --rm --no-deps publisher admin/seeds/demo.json --dry-run
```

Subir objetos y registrar PostgreSQL en un solo proceso:

```bash
docker compose -f docker-compose.yml -f docker-compose.admin.yml \
  run --rm publisher admin/seeds/demo.json --create-bucket --overwrite
```

`--overwrite` está limitado aquí a las claves controladas `seed/...`. No hace pública ninguna política. Si SQL falla, los objetos quedan para reintentar y la transacción se revierte.

### Alternativa: objetos manuales + SQL

1. Sube los archivos a las claves indicadas por el dry-run. También puedes subir solamente los objetos:

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.admin.yml \
     run --rm publisher admin/seeds/demo.json --create-bucket --upload-only --overwrite
   ```

2. Registra el batch SQL:

   ```bash
   docker compose exec -T db sh -lc \
     'PGPASSWORD="$POSTGRES_ADMIN_PASSWORD" psql -U harajuku_admin -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' \
     < seed-initial-data.sql
   ```

El SQL y el JSON son equivalentes y repetibles; no necesitas ejecutar ambos.

## 5. Publicar contenido real desde tu PC

Estructura recomendada en tu PC:

```text
mi-publicacion/
├── manifest.json
└── images/
    └── portada.jpg
```

1. Copia `admin/templates/publication.json` como `manifest.json`.
2. Añade tus imágenes y edita textos, créditos, slugs y fechas.
3. Elimina del JSON los elementos `snaps` o `home_hero` que no quieras modificar. Cada elemento del hero reemplaza explícitamente su `slot`; si su imagen estaba en otro slot, se mueve al nuevo y deja libre el anterior.
4. Copia la carpeta al servidor, dentro de `admin/incoming/` (ignorado por Git):

   ```bash
   scp -r ./mi-publicacion tu_usuario@IP_DEL_SERVIDOR:/ruta/al/repo/admin/incoming/
   ```

Campos importantes:

- `file`: ruta relativa al manifiesto.
- `prefix`: prefijo para una clave versionada con SHA-256. Es la opción recomendada.
- `key`: clave exacta; úsala para cargas manuales controladas, no para actualizaciones rutinarias.
- `alt_text`: descripción de la imagen, no un nombre de archivo.
- `slug`: minúsculas y kebab-case; actualiza la publicación existente con el mismo section/slug.
- `is_published: false`: borrador. Para mostrar una entrada, actívalo y usa una `published_at` pasada o presente.
- Snap actualmente depende de `is_published`; una fecha futura no lo oculta por sí sola.
- `body_html`: se vuelve a sanitizar al renderizar la página.

Valida y publica:

```bash
docker compose -f docker-compose.yml -f docker-compose.admin.yml \
  run --rm --no-deps publisher admin/incoming/mi-publicacion/manifest.json --dry-run

docker compose -f docker-compose.yml -f docker-compose.admin.yml \
  run --rm --no-deps publisher admin/incoming/mi-publicacion/manifest.json
```

Para actualizar, repite el mismo manifiesto. Si cambió el contenido de una imagen con `prefix`, se crea una clave nueva y se actualiza la referencia. Los objetos antiguos se conservan; bórralos manualmente solo después de comprobar que ninguna fila los referencia.

Si subiste objetos desde la consola, usa las claves exactas mostradas por `--dry-run` y ejecuta el mismo comando con `--skip-upload`. El publicador verificará que existan antes de abrir la transacción SQL.

## 5b. Carga masiva con CSV (muchas publicaciones)

```text
admin/incoming/lote-enero/
└── images/
    ├── fashion/   coord-lolita.jpg ...
    ├── beauty/    romand-tint.webp ...
    └── snap/      parque-agua-azul.jpg ...
```

```bash
python3 scripts/make_manifest.py init  admin/incoming/lote-enero   # crea entries.csv y snaps.csv
# edita los CSV en Excel/LibreOffice (acepta «,» o «;»)
python3 scripts/make_manifest.py build admin/incoming/lote-enero   # genera y valida manifest.json
sh scripts/bulk-publish.sh                                         # dry-run de todos los lotes
sh scripts/bulk-publish.sh --apply --create-bucket                 # publica todos los lotes
```

`make_manifest.py` solo usa la librería estándar de Python. Si el servidor no tiene `python3`:
`docker run --rm -v "$PWD":/w -w /w python:3.11-slim python scripts/make_manifest.py build admin/incoming/lote-enero`.
Columnas útiles: `tags` separadas por `|`, `body_file` apunta a un `.html` del lote, `hero_slot` pone esa imagen en el hero, `is_published` acepta `sí/no`. Vuelve a ejecutar `build` + `--apply` para actualizar: es repetible por `section/slug`.

## 6. Batch SQL para contenido real

1. Copia `admin/templates/batch.sql` a `admin/incoming/mi-batch.sql`.
2. Sube los objetos manualmente y escribe sus claves exactas en el SQL.
3. Elimina las secciones que no uses, especialmente el bloque hero si no quieres reemplazar slots.
4. Ejecuta con `ON_ERROR_STOP=1`:

   ```bash
   docker compose exec -T db sh -lc \
     'PGPASSWORD="$POSTGRES_ADMIN_PASSWORD" psql -U harajuku_admin -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' \
     < admin/incoming/mi-batch.sql
   ```

Para varios elementos, añade filas a los `VALUES` de `batch_assets`, `batch_entries`, `batch_snaps` y `batch_hero`. No escribas IDs: los joins obtienen `media_assets.id` por `(bucket, object_key)`. El batch completo se revierte si una sentencia falla.

## 7. Verificar y cerrar

```bash
docker compose exec -T db sh -lc \
  'PGPASSWORD="$POSTGRES_ADMIN_PASSWORD" psql -U harajuku_admin -d "$POSTGRES_DB" -c "SELECT section, slug, is_published, published_at FROM entries ORDER BY updated_at DESC LIMIT 10;"'

docker compose logs --tail=100 web
# IP = WEB_BIND_ADDRESS de .env (por defecto 192.168.0.231).
curl -I http://192.168.0.231:8000/
```

Comprueba Home, Fashion, Beauty, Snap y una imagen `/media/<object_key>`. Después desactiva el override como se indicó en la sección 3 y cierra el túnel SSH.

Ante un 503, revisa `docker compose logs web db rustfs`: subir más archivos no corrige una base sin esquema, credenciales inválidas o un bucket inaccesible.
