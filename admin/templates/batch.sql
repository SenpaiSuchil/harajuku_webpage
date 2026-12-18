-- Plantilla para registrar un batch cuando los objetos YA están en RustFS.
-- Copia este archivo, reemplaza los valores y elimina las secciones que no uses.
-- Todo se confirma o revierte en una sola transacción. No uses IDs numéricos.
-- En literales SQL, una comilla simple se escribe duplicada: L'Heroine -> L''Heroine.
-- Para evitar escaping manual, usa scripts/publish.py con publication.json.

BEGIN;
SET LOCAL harajuku.bucket = 'harajuku-public';

CREATE TEMP TABLE batch_assets (
    object_key TEXT PRIMARY KEY,
    alt_text TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    width INTEGER,
    height INTEGER
) ON COMMIT DROP;

INSERT INTO batch_assets VALUES
('fashion/reemplaza-slug/portada-v1.jpg',
 'REEMPLAZA: texto alternativo', 'image/jpeg', 1600, 1200);

INSERT INTO media_assets (bucket, object_key, alt_text, mime_type, width, height)
SELECT current_setting('harajuku.bucket', true), object_key, alt_text, mime_type, width, height
FROM batch_assets
ON CONFLICT (bucket, object_key) DO UPDATE SET
    alt_text = EXCLUDED.alt_text,
    mime_type = EXCLUDED.mime_type,
    width = EXCLUDED.width,
    height = EXCLUDED.height;

CREATE TEMP TABLE batch_entries (
    section TEXT NOT NULL,
    kind TEXT NOT NULL,
    slug TEXT NOT NULL,
    title TEXT NOT NULL,
    excerpt TEXT NOT NULL,
    body_html TEXT,
    cover_key TEXT,
    author_name TEXT,
    category TEXT,
    category_slug TEXT,
    tags JSONB NOT NULL,
    credits JSONB NOT NULL,
    details JSONB NOT NULL,
    published_at TIMESTAMPTZ NOT NULL,
    is_featured BOOLEAN NOT NULL,
    is_published BOOLEAN NOT NULL,
    PRIMARY KEY (section, slug)
) ON COMMIT DROP;

INSERT INTO batch_entries VALUES
('fashion', 'coord', 'reemplaza-slug',
 'REEMPLAZA: título editorial',
 'REEMPLAZA: resumen breve.',
 '<p>REEMPLAZA: cuerpo editorial.</p>',
 'fashion/reemplaza-slug/portada-v1.jpg',
 'Harajuku Pals', 'Lolita', 'lolita',
 '["lolita", "coord", "gdl"]'::jsonb,
 '[{"role":"photography","person":{"name":"Nombre","url":null}}]'::jsonb,
 '{}'::jsonb,
 '2027-01-15T18:00:00-06:00', false, false);

-- Cada validación está junto a su sección para poder eliminar bloques completos.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM batch_entries AS b
        LEFT JOIN media_assets AS m
          ON m.bucket = current_setting('harajuku.bucket', true)
         AND m.object_key = b.cover_key
        WHERE b.cover_key IS NOT NULL AND m.id IS NULL
    ) THEN
        RAISE EXCEPTION 'Hay cover_key de entries sin media_asset; corrige el batch';
    END IF;
END $$;

INSERT INTO entries (
    section, kind, slug, title, excerpt, body_html, cover_media_id,
    author_name, category, category_slug, tags, credits, details,
    published_at, is_featured, is_published
)
SELECT b.section, b.kind, b.slug, b.title, b.excerpt, b.body_html, m.id,
       b.author_name, b.category, b.category_slug, b.tags, b.credits, b.details,
       b.published_at, b.is_featured, b.is_published
FROM batch_entries AS b
LEFT JOIN media_assets AS m
  ON m.bucket = current_setting('harajuku.bucket', true)
 AND m.object_key = b.cover_key
ON CONFLICT (section, slug) DO UPDATE SET
    kind = EXCLUDED.kind, title = EXCLUDED.title, excerpt = EXCLUDED.excerpt,
    body_html = EXCLUDED.body_html, cover_media_id = EXCLUDED.cover_media_id,
    author_name = EXCLUDED.author_name, category = EXCLUDED.category,
    category_slug = EXCLUDED.category_slug, tags = EXCLUDED.tags,
    credits = EXCLUDED.credits, details = EXCLUDED.details,
    published_at = EXCLUDED.published_at, is_featured = EXCLUDED.is_featured,
    is_published = EXCLUDED.is_published, updated_at = NOW();

CREATE TEMP TABLE batch_snaps (
    slug TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    cover_key TEXT,
    occurred_on DATE NOT NULL,
    location TEXT,
    photo_count INTEGER,
    is_featured BOOLEAN NOT NULL,
    is_published BOOLEAN NOT NULL,
    published_at TIMESTAMPTZ
) ON COMMIT DROP;

INSERT INTO batch_snaps VALUES
('reemplaza-snap-slug', 'REEMPLAZA: título de sesión',
 'fashion/reemplaza-slug/portada-v1.jpg', '2027-01-10',
 'REEMPLAZA: ubicación pública', 20, false, false,
 '2027-01-15T18:00:00-06:00');

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM batch_snaps AS b
        LEFT JOIN media_assets AS m
          ON m.bucket = current_setting('harajuku.bucket', true)
         AND m.object_key = b.cover_key
        WHERE b.cover_key IS NOT NULL AND m.id IS NULL
    ) THEN
        RAISE EXCEPTION 'Hay cover_key de snaps sin media_asset; corrige el batch';
    END IF;
END $$;

INSERT INTO snap_sessions (
    slug, title, cover_media_id, occurred_on, location, photo_count,
    is_featured, is_published, published_at
)
SELECT b.slug, b.title, m.id, b.occurred_on, b.location, b.photo_count,
       b.is_featured, b.is_published, b.published_at
FROM batch_snaps AS b
LEFT JOIN media_assets AS m
  ON m.bucket = current_setting('harajuku.bucket', true)
 AND m.object_key = b.cover_key
ON CONFLICT (slug) DO UPDATE SET
    title = EXCLUDED.title, cover_media_id = EXCLUDED.cover_media_id,
    occurred_on = EXCLUDED.occurred_on, location = EXCLUDED.location,
    photo_count = EXCLUDED.photo_count, is_featured = EXCLUDED.is_featured,
    is_published = EXCLUDED.is_published, published_at = EXCLUDED.published_at,
    updated_at = NOW();

-- IMPORTANTE: cada fila reemplaza el slot indicado y mueve la imagen si estaba
-- en otro slot. Elimina esta sección completa si no quieres modificar el hero.
-- media_id sigue siendo la clave primaria real.
CREATE TEMP TABLE batch_hero (
    slot INTEGER PRIMARY KEY,
    object_key TEXT NOT NULL UNIQUE,
    is_enabled BOOLEAN NOT NULL
) ON COMMIT DROP;

INSERT INTO batch_hero VALUES
(99, 'fashion/reemplaza-slug/portada-v1.jpg', false);

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM batch_hero AS b
        LEFT JOIN media_assets AS m
          ON m.bucket = current_setting('harajuku.bucket', true)
         AND m.object_key = b.object_key
        WHERE m.id IS NULL
    ) THEN
        RAISE EXCEPTION 'Hay object_key del hero sin media_asset; corrige el batch';
    END IF;
END $$;

LOCK TABLE home_hero IN EXCLUSIVE MODE;
DELETE FROM home_hero AS h
WHERE h.sort_order IN (SELECT slot FROM batch_hero)
   OR h.media_id IN (
       SELECT m.id FROM batch_hero AS b
       JOIN media_assets AS m
         ON m.bucket = current_setting('harajuku.bucket', true)
        AND m.object_key = b.object_key
   );
INSERT INTO home_hero (media_id, sort_order, is_enabled)
SELECT m.id, b.slot, b.is_enabled
FROM batch_hero AS b
JOIN media_assets AS m
  ON m.bucket = current_setting('harajuku.bucket', true)
 AND m.object_key = b.object_key;

-- Estas validaciones no comprueban la existencia física en RustFS; verifica ese
-- paso desde la consola o con publisher antes de registrar el batch.

COMMIT;
