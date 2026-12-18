-- ============================================================================
-- PostgreSQL Database Initialization Script for Harajuku GDL
-- ============================================================================
-- Este script crea las tablas y usuarios necesarios para la aplicación.
-- NO incluye datos de ejemplo - es solo esquema.
--
-- Uso:
--   1. Copiar a init-db.sql en el directorio del proyecto
--   2. Docker Compose ejecutará automáticamente al iniciar PostgreSQL
--   3. El usuario debe tener permisos de creación de tablas
--
-- Seguridad:
--   - El usuario 'harajuku_reader' tiene acceso LIMITADO (solo SELECT)
--   - El usuario 'harajuku_admin' es para migraciones y carga de contenido
-- ============================================================================

-- ============================================================================
-- USUARIOS Y PERMISOS
-- ============================================================================

-- Usuario para lectura de la aplicación (usado por Flask)
-- Se crea con un DO block porque el usuario se crea en el entrypoint
-- Pero podemos definir el rol aquí

-- Rol para lectura de la aplicación
CREATE ROLE harajuku_reader WITH LOGIN PASSWORD '${POSTGRES_PASSWORD}' INHERIT;

-- Rol administrador para migraciones y carga de contenido
CREATE USER harajuku_admin WITH PASSWORD '${POSTGRES_ADMIN_PASSWORD:-change_me_immediately}' VALID UNTIL 'infinity';
GRANT harajuku_admin TO postgres;

-- ============================================================================
-- TABLA: media_assets
-- Metadatos de imágenes y PDFs almacenados en MinIO
-- ============================================================================
CREATE TABLE IF NOT EXISTS media_assets (
    id              BIGSERIAL PRIMARY KEY,
    bucket          TEXT NOT NULL CHECK (bucket = '${MINIO_BUCKET:-harajuku-public}'),
    object_key      TEXT NOT NULL,
    alt_text        TEXT NOT NULL,
    mime_type       TEXT,
    width           INTEGER,
    height          INTEGER,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT unique_media_assets UNIQUE (bucket, object_key)
);

-- Índices para media_assets
CREATE INDEX IF NOT EXISTS idx_media_assets_bucket ON media_assets(bucket);
CREATE INDEX IF NOT EXISTS idx_media_assets_object_key ON media_assets(object_key);

-- ============================================================================
-- TABLA: entries
-- Contenido editorial (fashion, beauty, product reviews)
-- ============================================================================
CREATE TABLE IF NOT EXISTS entries (
    id                  BIGSERIAL PRIMARY KEY,
    section             TEXT NOT NULL,
    kind                TEXT NOT NULL,
    slug                TEXT NOT NULL,
    title               TEXT NOT NULL,
    excerpt             TEXT NOT NULL,
    body_html           TEXT,
    cover_media_id      BIGINT REFERENCES media_assets(id) ON DELETE SET NULL,
    author_name         TEXT,
    category            TEXT,
    category_slug       TEXT,
    tags                JSONB NOT NULL DEFAULT '[]',
    credits             JSONB NOT NULL DEFAULT '[]',
    details             JSONB NOT NULL DEFAULT '{}',
    published_at        TIMESTAMPTZ NOT NULL,
    is_featured         BOOLEAN NOT NULL DEFAULT FALSE,
    is_published        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

-- Restricción única por sección y slug
CREATE UNIQUE INDEX IF NOT EXISTS idx_entries_section_slug ON entries(section, slug);

-- Índices recomendados según docs/content-schema.md
CREATE INDEX IF NOT EXISTS idx_entries_section_published ON entries(section, is_published, is_featured, published_at DESC);
CREATE INDEX IF NOT EXISTS idx_entries_category_slug ON entries(section, category_slug);
CREATE INDEX IF NOT EXISTS idx_entries_kind ON entries(section, kind);
CREATE INDEX IF NOT EXISTS idx_entries_tags ON entries USING GIN (tags);

-- ============================================================================
-- TABLA: snap_sessions
-- Sesiones de fotos/coberturas de Snapchat/Instagram
-- ============================================================================
CREATE TABLE IF NOT EXISTS snap_sessions (
    id              BIGSERIAL PRIMARY KEY,
    slug            TEXT UNIQUE,
    title           TEXT NOT NULL,
    cover_media_id  BIGINT REFERENCES media_assets(id) ON DELETE SET NULL,
    occurred_on     DATE NOT NULL,
    location        TEXT,
    photo_count     INTEGER,
    is_featured     BOOLEAN NOT NULL DEFAULT FALSE,
    is_published    BOOLEAN NOT NULL DEFAULT FALSE,
    published_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

-- Índice recomendado según docs/content-schema.md
CREATE INDEX IF NOT EXISTS idx_snap_sessions_published_featured ON snap_sessions(is_published, is_featured, occurred_on DESC);

-- ============================================================================
-- TABLA: home_hero
-- Sección de banner principal en la página de inicio
-- ============================================================================
CREATE TABLE IF NOT EXISTS home_hero (
    media_id        BIGINT PRIMARY KEY REFERENCES media_assets(id) ON DELETE CASCADE,
    sort_order      INTEGER NOT NULL DEFAULT 0,
    is_enabled      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- Índice para ordenamiento
CREATE INDEX IF NOT EXISTS idx_home_hero_sort_order ON home_hero(sort_order);

-- ============================================================================
-- VISTAS PARA CONSULTA COMÁTICA
-- ============================================================================

-- Vista para entries con información de media
CREATE OR REPLACE VIEW entries_with_media AS
SELECT
    e.*,
    m.bucket AS cover_bucket,
    m.object_key AS cover_key,
    m.alt_text AS cover_alt
FROM entries e
LEFT JOIN media_assets m ON m.id = e.cover_media_id;

-- ============================================================================
-- TRIGGERS PARA timestamps automáticos
-- ============================================================================

CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_entries_updated_at
    BEFORE UPDATE ON entries
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_snap_sessions_updated_at
    BEFORE UPDATE ON snap_sessions
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- ============================================================================
-- PERMISOS DE ACCESO
-- ============================================================================

-- Permisos para harajuku_reader (usuario de la aplicación)
GRANT CONNECT ON DATABASE ${POSTGRES_DB:-harajuku} TO harajuku_reader;
GRANT USAGE ON SCHEMA public TO harajuku_reader;
GRANT SELECT ON TABLE media_assets TO harajuku_reader;
GRANT SELECT ON TABLE entries TO harajuku_reader;
GRANT SELECT ON TABLE snap_sessions TO harajuku_reader;
GRANT SELECT ON TABLE home_hero TO harajuku_reader;
GRANT SELECT ON entries_with_media TO harajuku_reader;
GRANT USAGE, SELECT ON SEQUENCE media_assets_id_seq TO harajuku_reader;
GRANT USAGE, SELECT ON SEQUENCE entries_id_seq TO harajuku_reader;
GRANT USAGE, SELECT ON SEQUENCE snap_sessions_id_seq TO harajuku_reader;

-- Permisos para harajuku_admin (usuario de migración/administración)
GRANT ALL PRIVILEGES ON DATABASE ${POSTGRES_DB:-harajuku} TO harajuku_admin;
GRANT ALL PRIVILEGES ON SCHEMA public TO harajuku_admin;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO harajuku_admin;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO harajuku_admin;

-- ============================================================================
-- COMENTARIOS
-- ============================================================================

COMMENT ON TABLE media_assets IS 'Metadatos de imágenes y PDFs para la aplicación';
COMMENT ON TABLE entries IS 'Contenido editorial publicado por la comunidad';
COMMENT ON TABLE snap_sessions IS 'Sesiones de fotos para la sección Snap';
COMMENT ON TABLE home_hero IS 'Banner principal en la página de inicio';

COMMENT ON COLUMN entries.is_published IS 'FALSE = borrador, TRUE = publicado (condicional)';
COMMENT ON COLUMN entries.is_featured IS 'TRUE aparece en sección destacada';
COMMENT ON COLUMN media_assets.bucket IS 'Debe coincidir con MINIO_BUCKET del Flask';
COMMENT ON COLUMN media_assets.object_key IS 'Ruta única para /media/<object_key>';