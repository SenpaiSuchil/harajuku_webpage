import json
import tempfile
import unittest
from pathlib import Path

from scripts import publish

ROOT = Path(__file__).resolve().parents[1]


class PublishManifestTests(unittest.TestCase):
    def test_demo_manifest_is_complete_and_uses_existing_files(self):
        plan = publish.prepare_manifest(ROOT / "admin/seeds/demo.json")
        self.assertEqual(len(plan["assets"]), 12)
        self.assertEqual(len(plan["entries"]), 6)
        self.assertEqual(len(plan["snaps"]), 3)
        self.assertEqual(len(plan["home_hero"]), 3)
        self.assertTrue(all(asset["source"].is_file() for asset in plan["assets"].values()))
        self.assertTrue(all(asset["object_key"].startswith("seed/") for asset in plan["assets"].values()))

    def test_demo_json_and_sql_seed_have_the_same_references(self):
        manifest = json.loads((ROOT / "admin/seeds/demo.json").read_text(encoding="utf-8"))
        seed_sql = (ROOT / "seed-initial-data.sql").read_text(encoding="utf-8")
        for asset in manifest["assets"]:
            self.assertIn(asset["key"], seed_sql)
        for entry in manifest["entries"]:
            self.assertIn(entry["slug"], seed_sql)
        for snap in manifest["snaps"]:
            self.assertIn(snap["slug"], seed_sql)

    def test_prefix_generates_stable_content_addressed_key(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "cover.jpg"
            image.write_bytes(b"first-content")
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "assets": [{
                    "name": "cover", "file": "cover.jpg", "prefix": "fashion/example",
                    "alt_text": "Cover",
                }],
                "entries": [], "snaps": [], "home_hero": [],
            }), encoding="utf-8")
            first = publish.prepare_manifest(manifest)["assets"]["cover"]["object_key"]
            second = publish.prepare_manifest(manifest)["assets"]["cover"]["object_key"]
            self.assertEqual(first, second)
            self.assertRegex(first, r"^fashion/example/[0-9a-f]{64}\.jpg$")

            image.write_bytes(b"changed-content")
            changed = publish.prepare_manifest(manifest)["assets"]["cover"]["object_key"]
            self.assertNotEqual(first, changed)

    def test_rejects_path_traversal_in_object_key(self):
        with self.assertRaisesRegex(publish.ManifestError, "Clave inválida"):
            publish.valid_key("fashion/../secret.jpg")

    def test_rejects_naive_publication_timestamp(self):
        with self.assertRaisesRegex(publish.ManifestError, "zona horaria"):
            publish.timestamp("2026-12-18T12:00:00", "published_at")

    def test_rejects_duplicate_asset_in_hero(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "cover.jpg").write_bytes(b"image")
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "assets": [{
                    "name": "cover", "file": "cover.jpg", "key": "seed/cover.jpg",
                    "alt_text": "Cover",
                }],
                "home_hero": [
                    {"slot": 1, "asset": "cover"},
                    {"slot": 2, "asset": "cover"},
                ],
            }), encoding="utf-8")
            with self.assertRaisesRegex(publish.ManifestError, "dos slots"):
                publish.prepare_manifest(manifest)

    def test_hero_swaps_delete_all_old_slots_before_inserting(self):
        class Cursor:
            def __init__(self):
                self.calls = []

            def execute(self, query, params=None):
                self.calls.append((query, params))

        cursor = Cursor()
        heroes = [
            {"slot": 1, "asset": "second", "is_enabled": True},
            {"slot": 2, "asset": "first", "is_enabled": True},
        ]
        publish.replace_hero_slots(cursor, heroes, {"first": 10, "second": 20})

        self.assertEqual(len(cursor.calls), 4)
        self.assertIn("LOCK TABLE", cursor.calls[0][0])
        self.assertIn("sort_order = ANY", cursor.calls[1][0])
        self.assertEqual(cursor.calls[1][1], ([1, 2], [20, 10]))
        self.assertTrue(all("INSERT INTO home_hero" in call[0] for call in cursor.calls[2:]))

    def test_batch_sql_validates_hero_keys_before_deleting_slots(self):
        batch = (ROOT / "admin/templates/batch.sql").read_text(encoding="utf-8")
        validation = batch.index("Hay object_key del hero sin media_asset")
        lock = batch.index("LOCK TABLE home_hero")
        self.assertLess(validation, lock)
        self.assertIn("object_key TEXT NOT NULL UNIQUE", batch)
        self.assertIn("OR h.media_id IN", batch)

    def test_init_sql_does_not_contain_unexpanded_environment_variables(self):
        schema = (ROOT / "init-db.sql").read_text(encoding="utf-8")
        self.assertNotIn("${POSTGRES", schema)
        self.assertNotIn("${MINIO", schema)
        self.assertIn("DROP CONSTRAINT IF EXISTS media_assets_bucket_check", schema)


if __name__ == "__main__":
    unittest.main()
