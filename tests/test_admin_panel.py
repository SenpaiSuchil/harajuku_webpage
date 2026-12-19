import io
import re
import unittest
from datetime import date, datetime, timezone

from admin_panel import create_app, forms
from admin_panel.storage import sniff_image
from admin_panel.store import DuplicateSlug, NotFound, Store

PASSWORD = "contraseña-de-prueba-larga"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


class FakeStorage:
    bucket = "harajuku-public"

    def __init__(self):
        self.objects = {}
        self.removed = []

    def put(self, key, data, mime_type):
        created = key not in self.objects
        self.objects[key] = (data, mime_type)
        return created

    def remove(self, key):
        self.removed.append(key)
        self.objects.pop(key, None)

    def open(self, key):
        raise KeyError(key)


class FakeStore:
    """Imita el comportamiento de Store en memoria (incluida la limpieza de huérfanas)."""

    def __init__(self):
        self.media = {}
        self.entries = {}
        self.snaps = {}
        self.hero = {}
        self.next_id = 1

    def _id(self):
        self.next_id += 1
        return self.next_id

    def _media(self, media):
        if not media:
            return None
        for media_id, row in self.media.items():
            if row["object_key"] == media["object_key"]:
                row["alt_text"] = media["alt_text"]
                return media_id
        media_id = self._id()
        self.media[media_id] = {"object_key": media["object_key"], "alt_text": media["alt_text"]}
        return media_id

    def _orphans(self, ids):
        keys = []
        for media_id in set(filter(None, ids)):
            used = any(e["cover_media_id"] == media_id for e in self.entries.values()) \
                or any(s["cover_media_id"] == media_id for s in self.snaps.values()) \
                or media_id in self.hero
            if not used and media_id in self.media:
                keys.append(self.media.pop(media_id)["object_key"])
        return keys

    def _with_cover(self, row):
        media = self.media.get(row.get("cover_media_id")) or {}
        return {**row, "cover_key": media.get("object_key"), "cover_alt": media.get("alt_text")}

    def list_entries(self):
        return [self._with_cover({"id": i, **e}) for i, e in self.entries.items()]

    def get_entry(self, entry_id):
        if entry_id not in self.entries:
            raise NotFound(entry_id)
        return self._with_cover({"id": entry_id, **self.entries[entry_id]})

    def save_entry(self, data, media=None, entry_id=None, remove_cover=False):
        for other_id, entry in self.entries.items():
            if other_id != entry_id and (entry["section"], entry["slug"]) == (data["section"], data["slug"]):
                raise DuplicateSlug(data["slug"])
        new_media = self._media(media)
        old = self.entries[entry_id]["cover_media_id"] if entry_id else None
        cover = new_media if media else (None if remove_cover else old)
        row = {k: v for k, v in data.items() if k != "cover_alt"}
        row["cover_media_id"] = cover
        entry_id = entry_id or self._id()
        self.entries[entry_id] = row
        return entry_id, self._orphans([old] if old != cover else [])

    def delete_entry(self, entry_id):
        row = self.entries.pop(entry_id)
        return self._orphans([row["cover_media_id"]])

    def list_snaps(self):
        return [self._with_cover({"id": i, **s}) for i, s in self.snaps.items()]

    def get_snap(self, snap_id):
        return self._with_cover({"id": snap_id, **self.snaps[snap_id]})

    def save_snap(self, data, media=None, snap_id=None, remove_cover=False):
        new_media = self._media(media)
        old = self.snaps[snap_id]["cover_media_id"] if snap_id else None
        cover = new_media if media else (None if remove_cover else old)
        snap_id = snap_id or self._id()
        self.snaps[snap_id] = {**{k: v for k, v in data.items() if k != "cover_alt"}, "cover_media_id": cover}
        return snap_id, self._orphans([old] if old != cover else [])

    def delete_snap(self, snap_id):
        return self._orphans([self.snaps.pop(snap_id)["cover_media_id"]])

    def list_hero(self):
        return [{"media_id": m, "sort_order": h["slot"], "is_enabled": h["enabled"],
                 "object_key": self.media[m]["object_key"], "alt_text": self.media[m]["alt_text"]}
                for m, h in sorted(self.hero.items(), key=lambda item: item[1]["slot"])]

    def set_hero(self, slot, media=None, media_id=None, is_enabled=True):
        media_id = self._media(media) if media else media_id
        replaced = [m for m, h in self.hero.items() if h["slot"] == slot and m != media_id]
        for m in replaced:
            del self.hero[m]
        self.hero[media_id] = {"slot": slot, "enabled": is_enabled}
        return self._orphans(replaced)

    def toggle_hero(self, media_id):
        self.hero[media_id]["enabled"] = not self.hero[media_id]["enabled"]

    def remove_hero(self, media_id):
        del self.hero[media_id]
        return self._orphans([media_id])

    def list_media(self):
        return [{"id": i, "object_key": m["object_key"], "alt_text": m["alt_text"], "mime_type": "image/png",
                 "created_at": None, "entry_count": 0, "snap_count": 0, "in_hero": i in self.hero}
                for i, m in self.media.items()]

    def delete_media(self, media_id):
        for entry in self.entries.values():
            if entry["cover_media_id"] == media_id:
                entry["cover_media_id"] = None
        self.hero.pop(media_id, None)
        return [self.media.pop(media_id)["object_key"]]


def entry_form(**overrides):
    data = {
        "section": "fashion", "kind": "coord", "title": "Coord lolita de octubre", "slug": "",
        "excerpt": "Un coord rosa.", "body": "Primer párrafo.\n\n## Detalles\n\nSegundo <párrafo>.",
        "published_at": "2026-12-18T18:00", "is_published": "on", "category": "Lolita",
        "tags": "lolita, #coord", "credit_role_0": "photography", "credit_name_0": "@foto",
        "credit_url_0": "https://instagram.com/foto", "cover_alt": "Chica con coord rosa",
    }
    data.update(overrides)
    return data


class AdminPanelTests(unittest.TestCase):
    def setUp(self):
        self.store = FakeStore()
        self.storage = FakeStorage()
        self.app = create_app({"ADMIN_PANEL_PASSWORD": PASSWORD, "SECRET_KEY": "test", "TESTING": True},
                              store=self.store, storage=self.storage)
        self.client = self.app.test_client()

    def csrf(self):
        page = self.client.get("/login").get_data(as_text=True)
        return re.search(r'name="csrf" value="([0-9a-f]+)"', page).group(1)

    def login(self):
        token = self.csrf()
        response = self.client.post("/login", data={"csrf": token, "password": PASSWORD})
        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as session:
            return session["csrf"]

    def post(self, url, data, image=None):
        data = dict(data, csrf=self.token)
        if image is not None:
            data["cover"] = (io.BytesIO(image), "foto.bin")
        return self.client.post(url, data=data, content_type="multipart/form-data")

    def test_refuses_to_start_without_a_strong_password(self):
        with self.assertRaises(RuntimeError):
            create_app({"ADMIN_PANEL_PASSWORD": "corta"}, store=self.store, storage=self.storage)

    def test_every_page_requires_login(self):
        for url in ("/", "/snaps", "/hero", "/media-library", "/entries/new"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertIn("/login", response.headers["Location"])

    def test_wrong_password_and_missing_csrf_are_rejected(self):
        token = self.csrf()
        self.client.application.config  # noqa: B018
        response = self.client.post("/login", data={"csrf": token, "password": "mala-contraseña-x"})
        self.assertIn("Contraseña incorrecta", response.get_data(as_text=True))
        self.assertEqual(self.client.post("/login", data={"password": PASSWORD}).status_code, 400)

    def test_create_entry_uploads_image_and_links_it(self):
        self.token = self.login()
        response = self.post("/entries/new", entry_form(), image=PNG)
        self.assertEqual(response.status_code, 302)
        (entry_id, entry), = self.store.entries.items()
        self.assertEqual(entry["slug"], "coord-lolita-de-octubre")
        self.assertEqual(entry["category_slug"], "lolita")
        self.assertEqual(entry["tags"], ["lolita", "coord"])
        self.assertEqual(entry["credits"], [{"role": "photography",
                                             "person": {"name": "@foto", "url": "https://instagram.com/foto"}}])
        self.assertEqual(entry["body_html"],
                         "<p>Primer párrafo.</p><h2>Detalles</h2><p>Segundo &lt;párrafo&gt;.</p>")
        self.assertEqual(entry["published_at"].utcoffset().total_seconds(), -6 * 3600)
        key = self.store.media[entry["cover_media_id"]]["object_key"]
        self.assertRegex(key, r"^fashion/coord-lolita-de-octubre/[0-9a-f]{64}\.png$")
        self.assertIn(key, self.storage.objects)

    def test_rejects_files_that_are_not_images(self):
        self.token = self.login()
        response = self.post("/entries/new", entry_form(), image=b"<?php echo 1; ?>")
        self.assertEqual(response.status_code, 422)
        self.assertIn("no es una imagen", response.get_data(as_text=True))
        self.assertEqual(self.store.entries, {})
        self.assertEqual(self.storage.objects, {})

    def test_duplicate_slug_keeps_form_and_removes_new_upload(self):
        self.token = self.login()
        self.post("/entries/new", entry_form(), image=PNG)
        response = self.post("/entries/new", entry_form(title="Otro título", slug="coord-lolita-de-octubre"), image=JPEG)
        self.assertEqual(response.status_code, 422)
        body = response.get_data(as_text=True)
        self.assertIn("Ya existe otra entrada", body)
        self.assertIn('value="Otro título"', body)
        self.assertEqual(len(self.storage.objects), 1)
        self.assertEqual(len(self.storage.removed), 1)

    def test_replacing_cover_deletes_the_old_unused_image(self):
        self.token = self.login()
        self.post("/entries/new", entry_form(), image=PNG)
        entry_id = next(iter(self.store.entries))
        old_key = self.store.media[self.store.entries[entry_id]["cover_media_id"]]["object_key"]
        edit_page = self.client.get(f"/entries/{entry_id}").get_data(as_text=True)
        self.assertIn("## Detalles", edit_page)  # el HTML simple vuelve a texto normal
        response = self.post(f"/entries/{entry_id}", entry_form(slug="coord-lolita-de-octubre"), image=JPEG)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.storage.removed, [old_key])
        self.assertNotIn(old_key, self.storage.objects)

    def test_delete_entry_removes_its_image(self):
        self.token = self.login()
        self.post("/entries/new", entry_form(), image=PNG)
        entry_id = next(iter(self.store.entries))
        self.post(f"/entries/{entry_id}/delete", {})
        self.assertEqual(self.store.entries, {})
        self.assertEqual(self.storage.objects, {})

    def test_beauty_entry_stores_brand_and_price(self):
        self.token = self.login()
        self.post("/entries/new", entry_form(section="beauty", kind="product_review", brand_name="Rom&nd",
                                             price_amount="280", price_qualifier="from"))
        entry = next(iter(self.store.entries.values()))
        self.assertEqual(entry["details"], {"brand_name": "Rom&nd",
                                            "price": {"amount": 280, "currency": "MXN", "qualifier": "from"}})
        self.assertIsNone(entry["cover_media_id"])

    def test_invalid_kind_for_section_is_rejected(self):
        self.token = self.login()
        response = self.post("/entries/new", entry_form(section="beauty", kind="coord"))
        self.assertEqual(response.status_code, 422)

    def test_snap_and_hero_flow(self):
        self.token = self.login()
        response = self.post("/snaps/new", {"title": "Picnic en Agua Azul", "occurred_on": "2026-12-01",
                                            "photo_count": "24", "is_published": "on", "cover_alt": "Grupo"}, image=PNG)
        self.assertEqual(response.status_code, 302)
        snap = next(iter(self.store.snaps.values()))
        self.assertEqual(snap["slug"], "picnic-en-agua-azul")
        self.assertEqual(snap["occurred_on"], date(2026, 12, 1))
        self.assertIsNotNone(snap["published_at"])

        self.post("/hero", {"slot": "1", "alt_text": "Portada", "is_enabled": "on"}, image=JPEG)
        hero_key = self.store.list_hero()[0]["object_key"]
        self.assertTrue(hero_key.startswith("hero/"))
        # Reemplazar el slot 1 con la foto de la sesión borra la imagen anterior del hero.
        self.post("/hero", {"slot": "1", "media_id": str(snap["cover_media_id"]), "is_enabled": "on"})
        self.assertEqual([h["media_id"] for h in self.store.list_hero()], [snap["cover_media_id"]])
        self.assertIn(hero_key, self.storage.removed)

    def test_media_library_delete(self):
        self.token = self.login()
        self.post("/hero", {"slot": "2", "alt_text": "Portada", "is_enabled": "on"}, image=PNG)
        media_id = next(iter(self.store.media))
        self.assertIn("Portada", self.client.get("/media-library").get_data(as_text=True))
        self.post(f"/media-library/{media_id}/delete", {})
        self.assertEqual(self.store.media, {})
        self.assertEqual(self.store.hero, {})
        self.assertEqual(self.storage.objects, {})


class FormHelperTests(unittest.TestCase):
    def test_sniff_image_recognizes_formats(self):
        self.assertEqual(sniff_image(PNG), ("image/png", ".png"))
        self.assertEqual(sniff_image(JPEG), ("image/jpeg", ".jpg"))
        self.assertEqual(sniff_image(b"RIFF\x00\x00\x00\x00WEBPVP8 "), ("image/webp", ".webp"))
        self.assertIsNone(sniff_image(b"%PDF-1.7"))

    def test_text_to_html_keeps_real_html_and_round_trips_simple_text(self):
        self.assertEqual(forms.text_to_html("<p>ya es <strong>HTML</strong></p>"), "<p>ya es <strong>HTML</strong></p>")
        self.assertEqual(forms.text_to_html("a\nb"), "<p>a<br>b</p>")
        self.assertIsNone(forms.text_to_html("   "))
        text = "Hola & adiós\n\n## Sub\n\nLínea 1\nLínea 2"
        self.assertEqual(forms.html_to_text(forms.text_to_html(text)), text)
        self.assertEqual(forms.html_to_text("<ul><li>x</li></ul>"), "<ul><li>x</li></ul>")

    def test_local_input_converts_to_guadalajara_time(self):
        value = datetime(2026, 12, 19, 0, 30, tzinfo=timezone.utc)
        self.assertEqual(forms.local_input(value), "2026-12-18T18:30")


class StoreSqlTests(unittest.TestCase):
    """Comprueba el SQL real que Store envía, sin servidor PostgreSQL."""

    class Cursor:
        def __init__(self, rows):
            self.rows = list(rows)
            self.queries = []

        def execute(self, query, params=None):
            self.queries.append((" ".join(query.split()), params))

        def fetchone(self):
            return self.rows.pop(0)

        def fetchall(self):
            return self.rows.pop(0)

    def store_with(self, cursor):
        store = Store("postgresql://x", "harajuku-public")
        from contextlib import contextmanager

        @contextmanager
        def fake_cursor():
            yield cursor
        store._cursor = fake_cursor
        return store

    def entry_data(self):
        return {**{field: None for field in ("body_html", "author_name", "category", "category_slug")},
                "section": "fashion", "kind": "coord", "slug": "a", "title": "A", "excerpt": "B",
                "tags": [], "credits": [], "details": {}, "published_at": datetime.now(timezone.utc),
                "is_featured": False, "is_published": True, "cover_alt": ""}

    def test_update_with_new_cover_cleans_up_previous_media(self):
        cursor = self.Cursor([{"id": 7}, {"cover_media_id": 3}, [{"object_key": "fashion/a/old.png"}]])
        store = self.store_with(cursor)
        media = {"object_key": "fashion/a/new.png", "alt_text": "x", "mime_type": "image/png"}
        entry_id, orphaned = store.save_entry(self.entry_data(), media=media, entry_id=11)
        self.assertEqual((entry_id, orphaned), (11, ["fashion/a/old.png"]))
        update = next(q for q in cursor.queries if q[0].startswith("UPDATE entries"))
        self.assertEqual(update[1]["cover_media_id"], 7)
        orphan_query = cursor.queries[-1]
        self.assertIn("DELETE FROM media_assets", orphan_query[0])
        self.assertIn("home_hero", orphan_query[0])
        self.assertEqual(orphan_query[1], ([3],))

    def test_update_keeping_cover_does_not_delete_anything(self):
        cursor = self.Cursor([{"cover_media_id": 3}])
        _, orphaned = self.store_with(cursor).save_entry(self.entry_data(), entry_id=11)
        self.assertEqual(orphaned, [])
        self.assertFalse(any("DELETE" in q[0] for q in cursor.queries))


if __name__ == "__main__":
    unittest.main()
