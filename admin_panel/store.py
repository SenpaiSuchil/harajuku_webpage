"""Operaciones PostgreSQL del panel. Usa harajuku_admin (DATABASE_ADMIN_URL), nunca el lector de Flask.

Cada método es una transacción: si algo falla, no se guarda nada. Los métodos que pueden
dejar imágenes sin uso devuelven sus object_key para que la ruta las borre de RustFS
*después* del commit.
"""

from contextlib import contextmanager
from pathlib import Path

MEDIA_UPSERT = """
    INSERT INTO media_assets (bucket, object_key, alt_text, mime_type)
    VALUES (%(bucket)s, %(object_key)s, %(alt_text)s, %(mime_type)s)
    ON CONFLICT (bucket, object_key) DO UPDATE SET
        alt_text = EXCLUDED.alt_text, mime_type = EXCLUDED.mime_type
    RETURNING id
"""

# Borra filas de media_assets que ya nadie referencia y devuelve sus claves.
ORPHAN_DELETE = """
    DELETE FROM media_assets AS m
    WHERE m.id = ANY(%s)
      AND NOT EXISTS (SELECT 1 FROM entries WHERE cover_media_id = m.id)
      AND NOT EXISTS (SELECT 1 FROM snap_sessions WHERE cover_media_id = m.id)
      AND NOT EXISTS (SELECT 1 FROM home_hero WHERE media_id = m.id)
      AND NOT EXISTS (SELECT 1 FROM contributors WHERE photo_media_id = m.id)
    RETURNING m.object_key
"""

ENTRY_FIELDS = (
    "section", "kind", "slug", "title", "excerpt", "body_html", "author_name", "category",
    "category_slug", "tags", "credits", "details", "published_at", "is_featured", "is_published",
)
CONTRIBUTOR_FIELDS = ("slug", "name", "roles", "bio", "location", "links", "sort_order", "is_published")
SCHEMA_FILE = Path(__file__).resolve().parents[1] / "init-db.sql"


def contributors_ddl(schema_file=SCHEMA_FILE):
    """Bloque «contributors» de init-db.sql: una sola definición para bootstrap y panel."""
    text = schema_file.read_text(encoding="utf-8")
    start = text.index("-- BEGIN contributors")
    end = text.index("-- END contributors")
    return text[start:end]


SNAP_FIELDS = (
    "slug", "title", "occurred_on", "location", "photo_count", "is_featured", "is_published", "published_at",
)


class DuplicateSlug(Exception):
    pass


class NotFound(Exception):
    pass


class Store:
    def __init__(self, database_url, bucket, connect_timeout=10):
        if not database_url:
            raise RuntimeError("Define DATABASE_ADMIN_URL (usuario harajuku_admin)")
        self.database_url = database_url
        self.bucket = bucket
        self.connect_timeout = connect_timeout

    @contextmanager
    def _cursor(self):
        import psycopg
        from psycopg.rows import dict_row

        try:
            with psycopg.connect(self.database_url, connect_timeout=self.connect_timeout,
                                 row_factory=dict_row) as connection:
                with connection.cursor() as cursor:
                    yield cursor
        except psycopg.errors.UniqueViolation as exc:
            raise DuplicateSlug(str(exc)) from exc

    # ------------------------------------------------------------------ helpers
    def _upsert_media(self, cursor, media):
        if not media:
            return None
        cursor.execute(MEDIA_UPSERT, {
            "bucket": self.bucket,
            "object_key": media["object_key"],
            "alt_text": media["alt_text"],
            "mime_type": media["mime_type"],
        })
        return cursor.fetchone()["id"]

    @staticmethod
    def _orphans(cursor, media_ids):
        media_ids = [media_id for media_id in set(media_ids) if media_id]
        if not media_ids:
            return []
        cursor.execute(ORPHAN_DELETE, (media_ids,))
        return [row["object_key"] for row in cursor.fetchall()]

    @staticmethod
    def _update_alt(cursor, media_id, alt_text):
        if media_id and alt_text:
            cursor.execute("UPDATE media_assets SET alt_text = %s WHERE id = %s", (alt_text, media_id))

    @staticmethod
    def _json_params(data):
        from psycopg.types.json import Jsonb

        params = dict(data)
        for field in ("tags", "credits", "details", "roles", "links"):
            if field in params:
                params[field] = Jsonb(params[field])
        return params

    def ensure_schema(self):
        """Crea la tabla contributors en bases ya existentes (idempotente, sin superusuario)."""
        with self._cursor() as cursor:
            cursor.execute(contributors_ddl())

    @staticmethod
    def _replace_links(cursor, table, owner_column, owner_id, links):
        """Reemplaza los créditos enlazados de una entrada o sesión."""
        cursor.execute(f"DELETE FROM {table} WHERE {owner_column} = %s", (owner_id,))
        for order, link in enumerate(links):
            cursor.execute(
                f"INSERT INTO {table} ({owner_column}, contributor_id, role, sort_order) "
                "VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (owner_id, link["contributor_id"], link["role"], order),
            )

    @staticmethod
    def _links(cursor, table, owner_column, owner_id):
        cursor.execute(
            f"SELECT contributor_id, role FROM {table} WHERE {owner_column} = %s ORDER BY sort_order",
            (owner_id,),
        )
        return cursor.fetchall()

    # ------------------------------------------------------------------ entries
    def list_entries(self):
        with self._cursor() as cursor:
            cursor.execute("""
                SELECT e.id, e.section, e.kind, e.slug, e.title, e.is_published, e.is_featured,
                       e.published_at, m.object_key AS cover_key
                FROM entries AS e LEFT JOIN media_assets AS m ON m.id = e.cover_media_id
                ORDER BY e.section, e.published_at DESC
            """)
            return cursor.fetchall()

    def get_entry(self, entry_id):
        with self._cursor() as cursor:
            cursor.execute("""
                SELECT e.*, m.object_key AS cover_key, m.alt_text AS cover_alt
                FROM entries AS e LEFT JOIN media_assets AS m ON m.id = e.cover_media_id
                WHERE e.id = %s
            """, (entry_id,))
            row = cursor.fetchone()
            if not row:
                raise NotFound(entry_id)
            row["linked_credits"] = self._links(cursor, "entry_contributors", "entry_id", entry_id)
        return row

    def save_entry(self, data, media=None, entry_id=None, remove_cover=False):
        """Crea o actualiza una entrada. Devuelve (id, claves_a_borrar_de_rustfs)."""
        with self._cursor() as cursor:
            new_media_id = self._upsert_media(cursor, media)
            params = self._json_params({field: data[field] for field in ENTRY_FIELDS})
            old_media_id = None
            if entry_id is None:
                params["cover_media_id"] = new_media_id
                columns = ", ".join((*ENTRY_FIELDS, "cover_media_id"))
                values = ", ".join(f"%({field})s" for field in (*ENTRY_FIELDS, "cover_media_id"))
                cursor.execute(f"INSERT INTO entries ({columns}) VALUES ({values}) RETURNING id", params)
                entry_id = cursor.fetchone()["id"]
            else:
                cursor.execute("SELECT cover_media_id FROM entries WHERE id = %s FOR UPDATE", (entry_id,))
                row = cursor.fetchone()
                if not row:
                    raise NotFound(entry_id)
                old_media_id = row["cover_media_id"]
                if media:
                    cover = new_media_id
                elif remove_cover:
                    cover = None
                else:
                    cover = old_media_id
                    self._update_alt(cursor, old_media_id, data.get("cover_alt"))
                params.update(cover_media_id=cover, id=entry_id)
                assignments = ", ".join(f"{field} = %({field})s" for field in (*ENTRY_FIELDS, "cover_media_id"))
                cursor.execute(f"UPDATE entries SET {assignments}, updated_at = NOW() WHERE id = %(id)s", params)
                if old_media_id == cover:
                    old_media_id = None
            self._replace_links(cursor, "entry_contributors", "entry_id", entry_id, data.get("linked_credits", []))
            return entry_id, self._orphans(cursor, [old_media_id])

    def delete_entry(self, entry_id):
        with self._cursor() as cursor:
            cursor.execute("DELETE FROM entries WHERE id = %s RETURNING cover_media_id", (entry_id,))
            row = cursor.fetchone()
            if not row:
                raise NotFound(entry_id)
            return self._orphans(cursor, [row["cover_media_id"]])

    # ------------------------------------------------------------------ snaps
    def list_snaps(self):
        with self._cursor() as cursor:
            cursor.execute("""
                SELECT s.id, s.slug, s.title, s.occurred_on, s.location, s.photo_count,
                       s.is_published, s.is_featured, m.object_key AS cover_key
                FROM snap_sessions AS s LEFT JOIN media_assets AS m ON m.id = s.cover_media_id
                ORDER BY s.occurred_on DESC
            """)
            return cursor.fetchall()

    def get_snap(self, snap_id):
        with self._cursor() as cursor:
            cursor.execute("""
                SELECT s.*, m.object_key AS cover_key, m.alt_text AS cover_alt
                FROM snap_sessions AS s LEFT JOIN media_assets AS m ON m.id = s.cover_media_id
                WHERE s.id = %s
            """, (snap_id,))
            row = cursor.fetchone()
            if not row:
                raise NotFound(snap_id)
            row["linked_credits"] = self._links(cursor, "snap_contributors", "snap_id", snap_id)
        return row

    def save_snap(self, data, media=None, snap_id=None, remove_cover=False):
        with self._cursor() as cursor:
            new_media_id = self._upsert_media(cursor, media)
            params = {field: data[field] for field in SNAP_FIELDS}
            old_media_id = None
            if snap_id is None:
                params["cover_media_id"] = new_media_id
                columns = ", ".join((*SNAP_FIELDS, "cover_media_id"))
                values = ", ".join(f"%({field})s" for field in (*SNAP_FIELDS, "cover_media_id"))
                cursor.execute(f"INSERT INTO snap_sessions ({columns}) VALUES ({values}) RETURNING id", params)
                snap_id = cursor.fetchone()["id"]
            else:
                cursor.execute("SELECT cover_media_id FROM snap_sessions WHERE id = %s FOR UPDATE", (snap_id,))
                row = cursor.fetchone()
                if not row:
                    raise NotFound(snap_id)
                old_media_id = row["cover_media_id"]
                if media:
                    cover = new_media_id
                elif remove_cover:
                    cover = None
                else:
                    cover = old_media_id
                    self._update_alt(cursor, old_media_id, data.get("cover_alt"))
                params.update(cover_media_id=cover, id=snap_id)
                assignments = ", ".join(f"{field} = %({field})s" for field in (*SNAP_FIELDS, "cover_media_id"))
                cursor.execute(f"UPDATE snap_sessions SET {assignments}, updated_at = NOW() WHERE id = %(id)s", params)
                if old_media_id == cover:
                    old_media_id = None
            self._replace_links(cursor, "snap_contributors", "snap_id", snap_id, data.get("linked_credits", []))
            return snap_id, self._orphans(cursor, [old_media_id])

    def delete_snap(self, snap_id):
        with self._cursor() as cursor:
            cursor.execute("DELETE FROM snap_sessions WHERE id = %s RETURNING cover_media_id", (snap_id,))
            row = cursor.fetchone()
            if not row:
                raise NotFound(snap_id)
            return self._orphans(cursor, [row["cover_media_id"]])

    # ------------------------------------------------------------------ hero
    def list_hero(self):
        with self._cursor() as cursor:
            cursor.execute("""
                SELECT h.media_id, h.sort_order, h.is_enabled, m.object_key, m.alt_text
                FROM home_hero AS h JOIN media_assets AS m ON m.id = h.media_id
                ORDER BY h.sort_order
            """)
            return cursor.fetchall()

    def set_hero(self, slot, media=None, media_id=None, is_enabled=True):
        """Pone una imagen (nueva o ya existente) en un slot; reemplaza lo que hubiera en ese slot."""
        with self._cursor() as cursor:
            if media:
                media_id = self._upsert_media(cursor, media)
            else:
                cursor.execute("SELECT id FROM media_assets WHERE id = %s", (media_id,))
                if not cursor.fetchone():
                    raise NotFound(media_id)
            cursor.execute("LOCK TABLE home_hero IN EXCLUSIVE MODE")
            cursor.execute(
                "DELETE FROM home_hero WHERE sort_order = %s OR media_id = %s RETURNING media_id",
                (slot, media_id),
            )
            replaced = [row["media_id"] for row in cursor.fetchall() if row["media_id"] != media_id]
            cursor.execute(
                "INSERT INTO home_hero (media_id, sort_order, is_enabled) VALUES (%s, %s, %s)",
                (media_id, slot, is_enabled),
            )
            return self._orphans(cursor, replaced)

    def toggle_hero(self, media_id):
        with self._cursor() as cursor:
            cursor.execute(
                "UPDATE home_hero SET is_enabled = NOT is_enabled WHERE media_id = %s RETURNING media_id",
                (media_id,),
            )
            if not cursor.fetchone():
                raise NotFound(media_id)

    def remove_hero(self, media_id):
        with self._cursor() as cursor:
            cursor.execute("DELETE FROM home_hero WHERE media_id = %s RETURNING media_id", (media_id,))
            if not cursor.fetchone():
                raise NotFound(media_id)
            return self._orphans(cursor, [media_id])

    # ------------------------------------------------------------------ contributors
    def list_contributors(self):
        with self._cursor() as cursor:
            cursor.execute("""
                SELECT c.id, c.slug, c.name, c.roles, c.location, c.sort_order, c.is_published,
                       m.object_key AS photo_key,
                       (SELECT COUNT(*) FROM entry_contributors WHERE contributor_id = c.id)
                     + (SELECT COUNT(*) FROM snap_contributors WHERE contributor_id = c.id) AS credit_count
                FROM contributors AS c LEFT JOIN media_assets AS m ON m.id = c.photo_media_id
                ORDER BY c.sort_order, c.name
            """)
            return cursor.fetchall()

    def get_contributor(self, contributor_id):
        with self._cursor() as cursor:
            cursor.execute("""
                SELECT c.*, m.object_key AS photo_key, m.alt_text AS photo_alt
                FROM contributors AS c LEFT JOIN media_assets AS m ON m.id = c.photo_media_id
                WHERE c.id = %s
            """, (contributor_id,))
            row = cursor.fetchone()
        if not row:
            raise NotFound(contributor_id)
        return row

    def save_contributor(self, data, media=None, contributor_id=None, remove_photo=False):
        with self._cursor() as cursor:
            new_media_id = self._upsert_media(cursor, media)
            params = self._json_params({field: data[field] for field in CONTRIBUTOR_FIELDS})
            old_media_id = None
            fields = (*CONTRIBUTOR_FIELDS, "photo_media_id")
            if contributor_id is None:
                params["photo_media_id"] = new_media_id
                columns = ", ".join(fields)
                values = ", ".join(f"%({field})s" for field in fields)
                cursor.execute(f"INSERT INTO contributors ({columns}) VALUES ({values}) RETURNING id", params)
                contributor_id = cursor.fetchone()["id"]
            else:
                cursor.execute("SELECT photo_media_id FROM contributors WHERE id = %s FOR UPDATE", (contributor_id,))
                row = cursor.fetchone()
                if not row:
                    raise NotFound(contributor_id)
                old_media_id = row["photo_media_id"]
                if media:
                    photo = new_media_id
                elif remove_photo:
                    photo = None
                else:
                    photo = old_media_id
                    self._update_alt(cursor, old_media_id, data.get("photo_alt"))
                params.update(photo_media_id=photo, id=contributor_id)
                assignments = ", ".join(f"{field} = %({field})s" for field in fields)
                cursor.execute(f"UPDATE contributors SET {assignments}, updated_at = NOW() WHERE id = %(id)s", params)
                if old_media_id == photo:
                    old_media_id = None
            return contributor_id, self._orphans(cursor, [old_media_id])

    def delete_contributor(self, contributor_id):
        with self._cursor() as cursor:
            cursor.execute("DELETE FROM contributors WHERE id = %s RETURNING photo_media_id", (contributor_id,))
            row = cursor.fetchone()
            if not row:
                raise NotFound(contributor_id)
            return self._orphans(cursor, [row["photo_media_id"]])

    # ------------------------------------------------------------------ media library
    def list_media(self):
        with self._cursor() as cursor:
            cursor.execute("""
                SELECT m.id, m.object_key, m.alt_text, m.mime_type, m.created_at,
                       (SELECT COUNT(*) FROM entries WHERE cover_media_id = m.id) AS entry_count,
                       (SELECT COUNT(*) FROM snap_sessions WHERE cover_media_id = m.id) AS snap_count,
                       (SELECT COUNT(*) FROM contributors WHERE photo_media_id = m.id) AS contributor_count,
                       EXISTS (SELECT 1 FROM home_hero WHERE media_id = m.id) AS in_hero
                FROM media_assets AS m
                WHERE m.bucket = %s
                ORDER BY m.created_at DESC
            """, (self.bucket,))
            return cursor.fetchall()

    def delete_media(self, media_id):
        """Borra la imagen: entradas, sesiones y colaboradores que la usaban quedan sin foto y sale del hero."""
        with self._cursor() as cursor:
            cursor.execute("DELETE FROM media_assets WHERE id = %s RETURNING object_key", (media_id,))
            row = cursor.fetchone()
            if not row:
                raise NotFound(media_id)
            return [row["object_key"]]
