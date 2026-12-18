-- Seed SQL de demostración, equivalente a admin/seeds/demo.json.
-- Primero sube los objetos seed/* con el publicador o la consola RustFS.
-- Este archivo solo modifica PostgreSQL; no crea ni publica el bucket.
-- Es transaccional, repetible y no utiliza IDs numéricos fijos.

BEGIN;

-- Cambia esta única línea si MINIO_BUCKET tiene otro nombre.
SET LOCAL harajuku.bucket = 'harajuku-public';

CREATE TEMP TABLE seed_assets (
    object_key TEXT PRIMARY KEY,
    alt_text TEXT NOT NULL,
    mime_type TEXT NOT NULL
) ON COMMIT DROP;

INSERT INTO seed_assets (object_key, alt_text, mime_type) VALUES
('seed/home/hero-1.jpg', 'Harajuku Pals GDL, imagen editorial uno', 'image/jpeg'),
('seed/home/hero-2.jpg', 'Harajuku Pals GDL, imagen editorial dos', 'image/jpeg'),
('seed/home/hero-3.jpg', 'Harajuku Pals GDL, imagen editorial tres', 'image/jpeg'),
('seed/fashion/gyaru-guadalajara.jpg', 'Coord Gyaru fotografiado en Guadalajara', 'image/jpeg'),
('seed/fashion/lolita-centro.jpg', 'Coord Lolita clásico en el centro de Guadalajara', 'image/jpeg'),
('seed/fashion/guia-decora.jpg', 'Ejemplo de capas y accesorios del estilo Decora', 'image/jpeg'),
('seed/fashion/jirai-concierto.jpg', 'Coord Jirai Kei para un concierto', 'image/jpeg'),
('seed/beauty/romand-tint.jpg', 'Presentación del labial Rom&nd Juicy Lasting Tint', 'image/jpeg'),
('seed/beauty/skincare-piel-mixta.jpg', 'Productos para una rutina de skincare de piel mixta', 'image/jpeg'),
('seed/snap/parque-agua-azul.jpg', 'Sesión Snap de Harajuku Pals en Parque Agua Azul', 'image/jpeg'),
('seed/snap/centro-historico.jpg', 'Sesión Snap en el Centro Histórico de Guadalajara', 'image/jpeg'),
('seed/snap/coord-meetup.jpg', 'Coord Meetup de Harajuku Pals en Chapultepec', 'image/jpeg');

INSERT INTO media_assets (bucket, object_key, alt_text, mime_type)
SELECT current_setting('harajuku.bucket', true), object_key, alt_text, mime_type
FROM seed_assets
ON CONFLICT (bucket, object_key) DO UPDATE SET
    alt_text = EXCLUDED.alt_text,
    mime_type = EXCLUDED.mime_type;

CREATE TEMP TABLE seed_entries (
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
    is_published BOOLEAN NOT NULL
) ON COMMIT DROP;

INSERT INTO seed_entries VALUES
('fashion', 'article', 'el-regreso-del-gyaru-en-guadalajara',
 'El regreso del Gyaru en Guadalajara',
 'Del kogal noventero al gyaru moderno: una mirada a la escena local.',
 '<p>Contenido de demostración sobre el regreso del Gyaru en Guadalajara.</p><h2>Una comunidad viva</h2><p>Reemplaza este texto antes de usar el manifiesto como contenido real.</p>',
 'seed/fashion/gyaru-guadalajara.jpg', 'Harajuku Pals', 'Gyaru', 'gyaru',
 '["gyaru", "gdl", "demo"]', '[]', '{}',
 '2026-10-15T18:00:00-06:00', true, true),
('fashion', 'coord', 'coord-lolita-clasico-en-el-centro',
 'Coord: Lolita clásico en el centro',
 'Un coord de demostración fotografiado en el centro de Guadalajara.',
 '<p>Texto editorial de demostración para el coord Lolita.</p>',
 'seed/fashion/lolita-centro.jpg', 'Harajuku Pals', 'Lolita', 'lolita',
 '["lolita", "coord", "demo"]', '[]', '{}',
 '2026-10-12T18:00:00-06:00', false, true),
('fashion', 'guide', 'como-empezar-en-decora',
 'Cómo empezar en Decora',
 'Colores, capas y accesorios: una guía breve de demostración.',
 '<h2>Capas</h2><p>Contenido de prueba para explicar las capas.</p><h2>Accesorios</h2><p>Contenido de prueba sobre accesorios.</p>',
 'seed/fashion/guia-decora.jpg', 'Harajuku Pals', 'Decora', 'decora',
 '["decora", "guia", "demo"]', '[]', '{}',
 '2026-10-10T17:00:00-06:00', false, true),
('fashion', 'coord', 'coord-jirai-kei-para-concierto',
 'Coord: Jirai Kei para ir a un concierto',
 'Un coord oscuro con toques rosa, creado como contenido de prueba.',
 '<p>Texto editorial de demostración para el coord Jirai Kei.</p>',
 'seed/fashion/jirai-concierto.jpg', 'Harajuku Pals', 'Jirai Kei', 'jirai-kei',
 '["jirai-kei", "coord", "demo"]', '[]', '{}',
 '2026-10-08T17:00:00-06:00', false, true),
('beauty', 'product_review', 'review-romand-juicy-lasting-tint',
 'Rom&nd Juicy Lasting Tint',
 'Ficha de demostración para una reseña de labial.',
 '<p>Texto de demostración; sustitúyelo por una reseña real.</p>',
 'seed/beauty/romand-tint.jpg', 'Harajuku Pals', 'Labiales', 'labiales',
 '["beauty", "demo"]', '[]',
 '{"brand_name":"Rom&nd","price":{"amount":280,"currency":"MXN","qualifier":"exact"}}',
 '2026-10-02T16:00:00-06:00', false, true),
('beauty', 'tutorial', 'skincare-coreano-piel-mixta',
 'Rutina de skincare para piel mixta',
 'Tutorial de demostración con una estructura editorial sencilla.',
 NULL, 'seed/beauty/skincare-piel-mixta.jpg', 'Harajuku Pals', 'Piel', 'piel',
 '["skincare", "demo"]', '[]', '{}',
 '2026-10-06T16:00:00-06:00', false, true);

INSERT INTO entries (
    section, kind, slug, title, excerpt, body_html, cover_media_id,
    author_name, category, category_slug, tags, credits, details,
    published_at, is_featured, is_published
)
SELECT b.section, b.kind, b.slug, b.title, b.excerpt, b.body_html, m.id,
       b.author_name, b.category, b.category_slug, b.tags, b.credits, b.details,
       b.published_at, b.is_featured, b.is_published
FROM seed_entries AS b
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

CREATE TEMP TABLE seed_snaps (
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

INSERT INTO seed_snaps VALUES
('snap-parque-agua-azul-demo', 'Snap Session — Parque Agua Azul',
 'seed/snap/parque-agua-azul.jpg', '2026-10-15', 'Parque Agua Azul', 42,
 true, true, '2026-10-16T18:00:00-06:00'),
('snap-centro-historico-demo', 'Snap Session — Centro Histórico',
 'seed/snap/centro-historico.jpg', '2026-10-02', 'Centro GDL', 28,
 false, true, '2026-10-03T18:00:00-06:00'),
('snap-coord-meetup-demo', 'Snap Session — Coord Meetup',
 'seed/snap/coord-meetup.jpg', '2026-09-18', 'Chapultepec', 35,
 false, true, '2026-09-19T18:00:00-06:00');

INSERT INTO snap_sessions (
    slug, title, cover_media_id, occurred_on, location, photo_count,
    is_featured, is_published, published_at
)
SELECT b.slug, b.title, m.id, b.occurred_on, b.location, b.photo_count,
       b.is_featured, b.is_published, b.published_at
FROM seed_snaps AS b
LEFT JOIN media_assets AS m
  ON m.bucket = current_setting('harajuku.bucket', true)
 AND m.object_key = b.cover_key
ON CONFLICT (slug) DO UPDATE SET
    title = EXCLUDED.title, cover_media_id = EXCLUDED.cover_media_id,
    occurred_on = EXCLUDED.occurred_on, location = EXCLUDED.location,
    photo_count = EXCLUDED.photo_count, is_featured = EXCLUDED.is_featured,
    is_published = EXCLUDED.is_published, published_at = EXCLUDED.published_at,
    updated_at = NOW();

CREATE TEMP TABLE seed_hero (
    slot INTEGER PRIMARY KEY,
    object_key TEXT NOT NULL UNIQUE
) ON COMMIT DROP;
INSERT INTO seed_hero VALUES
(1, 'seed/home/hero-1.jpg'),
(2, 'seed/home/hero-2.jpg'),
(3, 'seed/home/hero-3.jpg');

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM seed_hero AS b
        LEFT JOIN media_assets AS m
          ON m.bucket = current_setting('harajuku.bucket', true)
         AND m.object_key = b.object_key
        WHERE m.id IS NULL
    ) THEN
        RAISE EXCEPTION 'Hay object_key del hero sin media_asset; corrige el seed';
    END IF;
END $$;

LOCK TABLE home_hero IN EXCLUSIVE MODE;
DELETE FROM home_hero AS h
WHERE h.sort_order IN (SELECT slot FROM seed_hero)
   OR h.media_id IN (
       SELECT m.id FROM seed_hero AS b
       JOIN media_assets AS m
         ON m.bucket = current_setting('harajuku.bucket', true)
        AND m.object_key = b.object_key
   );
INSERT INTO home_hero (media_id, sort_order, is_enabled)
SELECT m.id, b.slot, true
FROM seed_hero AS b
JOIN media_assets AS m
  ON m.bucket = current_setting('harajuku.bucket', true)
 AND m.object_key = b.object_key;

COMMIT;

SELECT section, slug, is_published FROM entries WHERE 'demo' IN (SELECT jsonb_array_elements_text(tags)) ORDER BY section, slug;
SELECT slug, is_published FROM snap_sessions WHERE slug LIKE '%-demo' ORDER BY slug;
SELECT sort_order, media_id FROM home_hero ORDER BY sort_order;
