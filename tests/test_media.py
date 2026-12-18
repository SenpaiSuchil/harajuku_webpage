import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from app import app
from content.errors import MediaNotFound
from content.minio_store import stat_object, validate_object_key


class FakeStoredObject:
    def __init__(self):
        self.closed = False
        self.released = False

    def stream(self, _chunk_size):
        yield b"fake-"
        yield b"image"

    def close(self):
        self.closed = True

    def release_conn(self):
        self.released = True


class FakeMinio:
    def __init__(self, content_type="image/jpeg"):
        self.content_type = content_type
        self.object = FakeStoredObject()
        self.get_calls = 0

    def stat_object(self, _bucket, _key):
        return SimpleNamespace(
            etag="abc123",
            last_modified=datetime(2026, 10, 12, tzinfo=timezone.utc),
            size=10,
            content_type=self.content_type,
        )

    def get_object(self, _bucket, _key):
        self.get_calls += 1
        return self.object


class MediaValidationTest(unittest.TestCase):
    def test_object_keys_are_validated(self):
        for key in ("cover.jpg", "fashion/story/cover-v1.jpg", "a/b/c.webp"):
            with self.subTest(key=key):
                self.assertTrue(validate_object_key(key))

        for key in ("", "/cover.jpg", "../secret", "a/../secret", "a//b", "a\\b", "a\x00b", "x" * 1025):
            with self.subTest(key=key):
                self.assertFalse(validate_object_key(key))


class MediaRouteTest(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True, CONTENT_SOURCE="mock")
        self.client = app.test_client()
        self.minio = FakeMinio()
        app.extensions["harajuku_minio"] = self.minio

    def tearDown(self):
        app.extensions.pop("harajuku_minio", None)

    def test_private_object_is_streamed_with_cache_headers(self):
        response = self.client.get("/media/fashion/story/cover-v1.jpg")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, b"fake-image")
        self.assertEqual(response.content_type, "image/jpeg")
        self.assertEqual(response.headers["ETag"], '"abc123"')
        self.assertEqual(response.headers["Content-Length"], "10")
        self.assertEqual(response.headers["Accept-Ranges"], "none")
        self.assertIn("max-age=86400", response.headers["Cache-Control"])
        self.assertTrue(self.minio.object.closed)
        self.assertTrue(self.minio.object.released)

    def test_head_does_not_download_the_object(self):
        response = self.client.head("/media/fashion/story/cover-v1.jpg")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, b"")
        self.assertEqual(self.minio.get_calls, 0)

    def test_etag_returns_not_modified(self):
        response = self.client.get(
            "/media/fashion/story/cover-v1.jpg",
            headers={"If-None-Match": '"abc123"'},
        )
        self.assertEqual(response.status_code, 304)
        self.assertEqual(self.minio.get_calls, 0)

    def test_active_or_unknown_media_types_are_not_served(self):
        self.minio.content_type = "image/svg+xml"
        response = self.client.get("/media/fashion/story/vector.svg")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.minio.get_calls, 0)

    def test_invalid_key_is_rejected_before_calling_minio(self):
        with patch("content.minio_store.get_client") as get_client:
            with self.assertRaises(MediaNotFound):
                stat_object("../secret")
            get_client.assert_not_called()


if __name__ == "__main__":
    unittest.main()
