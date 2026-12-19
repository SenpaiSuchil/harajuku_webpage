-- Harajuku GDL: esquema editorial y permisos.
-- Los roles y sus contraseñas se preparan en init-db.sh o scripts/bootstrap_db.py.
-- Este archivo no contiene variables de shell ni datos editoriales.

CREATE TABLE IF NOT EXISTS media_assets (
    id              BIGSERIAL PRIMARY KEY,
    bucket          TEXT NOT NULL CONSTRAINT media_assets_bucket_nonempty CHECK (bucket <> ''),
    object_key      TEXT NOT NULL CHECK (object_key <> ''),
    alt_text        TEXT NOT NULL,
    mime_type       TEXT,
    width           INTEGER CHECK (width IS NULL OR width > 0),
    height          INTEGER CHECK (height IS NULL OR height > 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT unique_media_assets UNIQUE (bucket, object_key)
);

CREATE INDEX IF NOT EXISTS idx_media_assets_bucket ON media_assets(bucket);
CREATE INDEX IF NOT EXISTS idx_media_assets_object_key ON media_assets(object_key);

-- Repara instalaciones que llegaron a crear el CHECK con una variable de bucket sin expandir.
ALTER TABLE media_assets DROP CONSTRAINT IF EXISTS media_assets_bucket_check;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'media_assets'::regclass AND conname = 'media_assets_bucket_nonempty'
    ) THEN
        ALTER TABLE media_assets
            ADD CONSTRAINT media_assets_bucket_nonempty CHECK (bucket <> '');
    END IF;
END $$;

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
    tags                JSONB NOT NULL DEFAULT '[]'::jsonb,
    credits             JSONB NOT NULL DEFAULT '[]'::jsonb,
    details             JSONB NOT NULL DEFAULT '{}'::jsonb,
    published_at        TIMESTAMPTZ NOT NULL,
    is_featured         BOOLEAN NOT NULL DEFAULT FALSE,
    is_published        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_entries_section_slug ON entries(section, slug);
CREATE INDEX IF NOT EXISTS idx_entries_section_published
    ON entries(section, is_published, is_featured, published_at DESC);
CREATE INDEX IF NOT EXISTS idx_entries_category_slug ON entries(section, category_slug);
CREATE INDEX IF NOT EXISTS idx_entries_kind ON entries(section, kind);
CREATE INDEX IF NOT EXISTS idx_entries_tags ON entries USING GIN(tags);

CREATE TABLE IF NOT EXISTS snap_sessions (
    id              BIGSERIAL PRIMARY KEY,
    slug            TEXT UNIQUE,
    title           TEXT NOT NULL,
    cover_media_id  BIGINT REFERENCES media_assets(id) ON DELETE SET NULL,
    occurred_on     DATE NOT NULL,
    location        TEXT,
    photo_count     INTEGER CHECK (photo_count IS NULL OR photo_count >= 0),
    is_featured     BOOLEAN NOT NULL DEFAULT FALSE,
    is_published    BOOLEAN NOT NULL DEFAULT FALSE,
    published_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_snap_sessions_published_featured
    ON snap_sessions(is_published, is_featured, occurred_on DESC);

CREATE TABLE IF NOT EXISTS home_hero (
    media_id        BIGINT PRIMARY KEY REFERENCES media_assets(id) ON DELETE CASCADE,
    sort_order      INTEGER NOT NULL DEFAULT 0,
    is_enabled      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_home_hero_sort_order ON home_hero(sort_order);

CREATE OR REPLACE VIEW entries_with_media AS
SELECT
    e.*,
    m.bucket AS cover_bucket,
    m.object_key AS cover_key,
    m.alt_text AS cover_alt
FROM entries AS e
LEFT JOIN media_assets AS m ON m.id = e.cover_media_id;

CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS update_entries_updated_at ON entries;
CREATE TRIGGER update_entries_updated_at
    BEFORE UPDATE ON entries
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

DROP TRIGGER IF EXISTS update_snap_sessions_updated_at ON snap_sessions;
CREATE TRIGGER update_snap_sessions_updated_at
    BEFORE UPDATE ON snap_sessions
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- El usuario editorial posee las tablas; la aplicación pública solo lee.
ALTER FUNCTION update_updated_at_column() OWNER TO harajuku_admin;
ALTER TABLE media_assets OWNER TO harajuku_admin;
ALTER TABLE entries OWNER TO harajuku_admin;
ALTER TABLE snap_sessions OWNER TO harajuku_admin;
ALTER TABLE home_hero OWNER TO harajuku_admin;
ALTER TABLE entries_with_media OWNER TO harajuku_admin;
ALTER SEQUENCE media_assets_id_seq OWNER TO harajuku_admin;
ALTER SEQUENCE entries_id_seq OWNER TO harajuku_admin;
ALTER SEQUENCE snap_sessions_id_seq OWNER TO harajuku_admin;

REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO harajuku_reader;
GRANT USAGE, CREATE ON SCHEMA public TO harajuku_admin;

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM harajuku_reader;
GRANT SELECT ON TABLE media_assets, entries, snap_sessions, home_hero TO harajuku_reader;
GRANT SELECT ON TABLE entries_with_media TO harajuku_reader;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM harajuku_reader;

GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO harajuku_admin;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO harajuku_admin;

ALTER DEFAULT PRIVILEGES FOR ROLE harajuku_admin IN SCHEMA public
    GRANT SELECT ON TABLES TO harajuku_reader;

-- BEGIN contributors
-- Personas de la comunidad (modelos, fotografía, redacción, maquillaje, marcas…).
-- admin_panel también ejecuta este bloque al arrancar como harajuku_admin, así que
-- debe ser idempotente y no requerir superusuario.
CREATE TABLE IF NOT EXISTS contributors (
    id              BIGSERIAL PRIMARY KEY,
    slug            TEXT NOT NULL UNIQUE,
    name            TEXT NOT NULL CHECK (name <> ''),
    roles           JSONB NOT NULL DEFAULT '[]'::jsonb,
    bio             TEXT,
    location        TEXT,
    photo_media_id  BIGINT REFERENCES media_assets(id) ON DELETE SET NULL,
    links           JSONB NOT NULL DEFAULT '[]'::jsonb,
    sort_order      INTEGER NOT NULL DEFAULT 0,
    is_published    BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_contributors_published ON contributors(is_published, sort_order, name);
CREATE INDEX IF NOT EXISTS idx_contributors_roles ON contributors USING GIN(roles);
DROP TRIGGER IF EXISTS update_contributors_updated_at ON contributors;
CREATE TRIGGER update_contributors_updated_at
    BEFORE UPDATE ON contributors
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
ALTER TABLE contributors OWNER TO harajuku_admin;
ALTER SEQUENCE contributors_id_seq OWNER TO harajuku_admin;
GRANT SELECT ON TABLE contributors TO harajuku_reader;

-- Créditos enlazados: quién participó en cada entrada y sesión Snap, y con qué rol.
-- Borrar la entrada/sesión o la persona borra solo el enlace.
CREATE TABLE IF NOT EXISTS entry_contributors (
    entry_id        BIGINT NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    contributor_id  BIGINT NOT NULL REFERENCES contributors(id) ON DELETE CASCADE,
    role            TEXT NOT NULL CHECK (role <> ''),
    sort_order      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (entry_id, contributor_id, role)
);
CREATE INDEX IF NOT EXISTS idx_entry_contributors_contributor ON entry_contributors(contributor_id);
CREATE TABLE IF NOT EXISTS snap_contributors (
    snap_id         BIGINT NOT NULL REFERENCES snap_sessions(id) ON DELETE CASCADE,
    contributor_id  BIGINT NOT NULL REFERENCES contributors(id) ON DELETE CASCADE,
    role            TEXT NOT NULL CHECK (role <> ''),
    sort_order      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (snap_id, contributor_id, role)
);
CREATE INDEX IF NOT EXISTS idx_snap_contributors_contributor ON snap_contributors(contributor_id);
ALTER TABLE entry_contributors OWNER TO harajuku_admin;
ALTER TABLE snap_contributors OWNER TO harajuku_admin;
GRANT SELECT ON TABLE entry_contributors, snap_contributors TO harajuku_reader;
-- END contributors

COMMENT ON TABLE contributors IS 'Colaboradores de la comunidad mostrados en /colaboradores';
COMMENT ON TABLE media_assets IS 'Metadatos de imágenes y PDFs almacenados en RustFS';
COMMENT ON TABLE entries IS 'Contenido editorial de Fashion y Beauty';
COMMENT ON TABLE snap_sessions IS 'Sesiones de fotos para Snap';
COMMENT ON TABLE home_hero IS 'Imágenes ordenadas para el hero de Home';
COMMENT ON COLUMN media_assets.bucket IS 'Debe coincidir con MINIO_BUCKET del servicio web';
COMMENT ON COLUMN media_assets.object_key IS 'Clave privada servida como /media/<object_key>';
