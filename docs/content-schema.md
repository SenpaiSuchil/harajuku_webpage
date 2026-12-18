# Contrato de datos para PostgreSQL y MinIO

Este documento describe las tablas que `content/repository.py` consulta. Es una referencia para construir la base manualmente; no es una migración ni crea objetos en la base de datos.

## Reglas de publicación

### Entradas

Una fila de `entries` aparece en el sitio solo cuando:

```text
is_published = TRUE
published_at <= NOW()
```

`is_featured = TRUE` la excluye del listado normal. El destacado de una sección es la entrada publicada y destacada con mayor `published_at`. Se recomienda mantener un solo destacado por sección. Home utiliza el destacado más reciente de `fashion`.

### Snap

Las sesiones con `is_featured = TRUE` se excluyen del listado normal. La destacada es la más reciente por `occurred_on`.

## Tabla `media_assets`

| Columna | Tipo sugerido | Nulos | Descripción |
|---|---|---|---|
| `id` | `BIGSERIAL` | No | Clave primaria |
| `bucket` | `TEXT` | No | Debe coincidir con `MINIO_BUCKET` |
| `object_key` | `TEXT` | No | Clave del objeto, sin `/` inicial |
| `alt_text` | `TEXT` | No | Texto alternativo editorial |
| `mime_type` | `TEXT` | Sí | Metadato informativo |
| `width` | `INTEGER` | Sí | Ancho de la imagen |
| `height` | `INTEGER` | Sí | Alto de la imagen |

Restricción recomendada: `UNIQUE (bucket, object_key)`.

La ruta pública de un registro es `/media/<object_key>`. El bucket nunca se incluye en la URL. Por ejemplo:

```text
bucket: harajuku-public
object_key: fashion/coord-01/cover-v1.jpg
URL: /media/fashion/coord-01/cover-v1.jpg
```

## Tabla `entries`

| Columna | Tipo sugerido | Nulos | Descripción |
|---|---|---|---|
| `id` | `BIGSERIAL` | No | Clave primaria |
| `section` | `TEXT` | No | Inicialmente `fashion` o `beauty` |
| `kind` | `TEXT` | No | `article`, `coord`, `guide`, `product_review`, `tutorial` |
| `slug` | `TEXT` | No | Slug único dentro de la sección |
| `title` | `TEXT` | No | Título visible |
| `excerpt` | `TEXT` | No | Extracto para tarjetas y cabecera |
| `body_html` | `TEXT` | Sí | Cuerpo editorial para detalle Fashion |
| `cover_media_id` | `BIGINT` | Sí | Referencia a `media_assets.id` |
| `author_name` | `TEXT` | Sí | Nombre público del autor |
| `category` | `TEXT` | Sí | Nombre visible, por ejemplo `Jirai Kei` |
| `category_slug` | `TEXT` | Sí | Filtro, por ejemplo `jirai-kei` |
| `tags` | `JSONB` | No | Array JSON de strings |
| `credits` | `JSONB` | No | Array JSON de créditos |
| `details` | `JSONB` | No | Campos variables de la sección |
| `published_at` | `TIMESTAMPTZ` | No | Fecha visible y de publicación |
| `is_featured` | `BOOLEAN` | No | Predeterminado `FALSE` |
| `is_published` | `BOOLEAN` | No | Predeterminado `FALSE` |

Restricción recomendada: `UNIQUE (section, slug)`. Usar slugs en minúsculas y kebab-case para el contenido nuevo. Los slugs mock antiguos siguen funcionando literalmente.

Índices recomendados:

```text
(section, is_published, is_featured, published_at DESC)
(section, category_slug)
(section, kind)
```

### Valores JSON de `tags`

```json
["lolita", "coord", "gdl"]
```

### Valores JSON de `credits`

```json
[
  {
    "role": "photography",
    "person": {
      "name": "@fotografo_gdl",
      "url": "https://instagram.com/fotografo_gdl"
    }
  },
  {
    "role": "model",
    "person": {
      "name": "@mariana_r",
      "url": null
    }
  }
]
```

Los roles reconocidos incluyen `photography`, `model`, `coord` y `styling`. Otros roles se muestran como texto legible.

### `details` para Beauty

Producto con precio exacto:

```json
{
  "brand_name": "Rom&nd",
  "price": {
    "amount": 280,
    "currency": "MXN",
    "qualifier": "exact"
  }
}
```

Precio orientativo:

```json
{
  "brand_name": "Varios",
  "price": {
    "amount": 90,
    "currency": "MXN",
    "qualifier": "from"
  }
}
```

Para guías y tutoriales sin marca o precio:

```json
{}
```

## Tabla `snap_sessions`

| Columna | Tipo sugerido | Nulos | Descripción |
|---|---|---|---|
| `id` | `BIGSERIAL` | No | Clave primaria |
| `slug` | `TEXT` | Sí | Reservado para una futura galería |
| `title` | `TEXT` | No | Nombre de la sesión |
| `cover_media_id` | `BIGINT` | Sí | Referencia a `media_assets.id` |
| `occurred_on` | `DATE` | No | Fecha de la sesión |
| `location` | `TEXT` | Sí | Ubicación editorial |
| `photo_count` | `INTEGER` | Sí | Número mostrado en la destacada |
| `is_featured` | `BOOLEAN` | No | Predeterminado `FALSE` |
| `is_published` | `BOOLEAN` | No | Predeterminado `FALSE` |

Índice recomendado: `(is_published, is_featured, occurred_on DESC)`.

La galería `snap_photos` no es necesaria para la interfaz actual y no se consulta todavía.

## Tabla `home_hero`

| Columna | Tipo sugerido | Nulos | Descripción |
|---|---|---|---|
| `media_id` | `BIGINT` | No | Clave primaria y referencia a `media_assets.id` |
| `sort_order` | `INTEGER` | No | Orden ascendente, predeterminado `0` |
| `is_enabled` | `BOOLEAN` | No | Predeterminado `TRUE` |

Tres imágenes reproducen el hero original. Una o dos también funcionan; en teléfonos se apilan verticalmente.

## Ejemplo conceptual de entrada Fashion

Este ejemplo muestra valores, no una sentencia SQL:

```json
{
  "section": "fashion",
  "kind": "coord",
  "slug": "coord-lolita-clasico-en-el-centro",
  "title": "Coord: Lolita clásico en el centro",
  "excerpt": "Un coord fotografiado en el centro de Guadalajara.",
  "body_html": "<p>Historia editorial del coord.</p>",
  "cover_media_id": 1,
  "author_name": "Mariana R.",
  "category": "Lolita",
  "category_slug": "lolita",
  "tags": ["lolita", "coord", "gdl"],
  "credits": [],
  "details": {},
  "published_at": "2026-10-12T18:00:00-06:00",
  "is_featured": false,
  "is_published": true
}
```

`body_html` se sanitiza al renderizar. Solo se conservan párrafos, encabezados secundarios, citas, listas, enlaces, énfasis e imágenes; scripts, estilos y atributos de eventos se eliminan.

## Reglas para objetos MinIO

- El bucket debe ser privado y contener únicamente material apto para publicación.
- La credencial de Flask necesita leer objetos de ese bucket, no escribir ni borrar.
- Usar claves como `fashion/<slug>/cover-v1.jpg` o `snap/<slug>/cover-v1.webp`.
- No usar claves vacías, con `/` inicial, `..`, `\`, segmentos repetidos o más de 1024 caracteres.
- Configurar correctamente el `Content-Type` del objeto.
- Tipos admitidos: `image/avif`, `image/gif`, `image/jpeg`, `image/png`, `image/webp` y `application/pdf`.
- SVG y HTML no se sirven para evitar contenido activo en el origen del sitio.
- No se implementa todavía streaming por rangos para video.

## Permisos

La aplicación ya solicita `default_transaction_read_only=on`, pero eso es defensa adicional, no sustituto de privilegios. Crear un usuario web con `CONNECT`, acceso al schema y `SELECT` limitado a:

```text
media_assets
entries
snap_sessions
home_hero
```

No compartir el usuario administrador con `DATABASE_URL`. La carga de contenido y la administración del bucket se realizan mediante credenciales separadas.
