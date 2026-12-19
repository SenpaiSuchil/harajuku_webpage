import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from app import app
from content.errors import ContentError
from content.media import media_url
from content.repository import (
    MockContentRepository,
    PostgresContentRepository,
    format_price,
    normalize_credits,
    pagination_view,
    safe_external_url,
)
from content.sanitize import sanitize_html


ARTICLE_ROW = {
    "id": 7,
    "section": "fashion",
    "kind": "coord",
    "slug": "coord-de-prueba",
    "title": "Coord de prueba",
    "excerpt": "Extracto de prueba",
    "body_html": "<p>Cuerpo</p>",
    "author_name": "Autora",
    "category": "Lolita",
    "category_slug": "lolita",
    "tags": ["lolita"],
    "credits": [{"role": "model", "person": {"name": "Modelo", "url": None}}],
    "details": {},
    "published_at": datetime(2026, 10, 12, tzinfo=timezone.utc),
    "is_featured": False,
    "cover_bucket": "harajuku-public",
    "cover_key": "fashion/coord-de-prueba/cover-v1.jpg",
    "cover_alt": "Coord fotografiado en Guadalajara",
}


class ViewModelTest(unittest.TestCase):
    def setUp(self):
        self.context = app.test_request_context("/")
        self.context.push()

    def tearDown(self):
        self.context.pop()

    def test_media_url_supports_local_and_private_objects(self):
        self.assertEqual(media_url("mock/foto1.jpg"), "/static/mock/foto1.jpg")
        self.assertEqual(
            media_url("fashion/test/cover.jpg", bucket="harajuku-public"),
            "/media/fashion/test/cover.jpg",
        )
        with self.assertRaises(ContentError):
            media_url("private/file.jpg", bucket="another-bucket")

    def test_editorial_html_is_sanitized(self):
        cleaned = str(sanitize_html(
            '<script>alert(1)</script><p onclick="alert(2)">Texto</p>'
            '<a href="javascript:alert(3)">Enlace</a><strong>Negritas</strong>'
        ))
        self.assertNotIn("script", cleaned)
        self.assertNotIn("onclick", cleaned)
        self.assertNotIn("javascript:", cleaned)
        self.assertIn("<p>Texto</p>", cleaned)
        self.assertIn("<strong>Negritas</strong>", cleaned)

    def test_price_and_credits_are_normalized(self):
        self.assertEqual(format_price({"amount": 280, "currency": "MXN"}), "$280 MXN")
        self.assertEqual(
            format_price({"amount": 90.5, "qualifier": "from"}),
            "desde $90.5 MXN",
        )
        self.assertEqual(normalize_credits({"fotos": "@fotografo"})[0]["role"], "Fotos")
        self.assertEqual(safe_external_url("https://instagram.com/example"), "https://instagram.com/example")
        self.assertIsNone(safe_external_url("javascript:alert(1)"))
        credit = normalize_credits([{"role": "model", "person": {"name": "Modelo", "url": "javascript:alert(1)"}}])[0]
        self.assertIsNone(credit["url"])

    def test_pagination_is_bounded(self):
        self.assertEqual(pagination_view(999, 6, 13)["page"], 3)
        self.assertEqual(pagination_view(0, 6, 13)["page"], 1)
        self.assertEqual(pagination_view(1, 6, 0)["total_pages"], 0)


class PostgresRepositoryTest(unittest.TestCase):
    def setUp(self):
        self.context = app.test_request_context("/fashion")
        self.context.push()
        self.repository = PostgresContentRepository()

    def tearDown(self):
        self.context.pop()

    @patch("content.repository.fetch_all")
    @patch("content.repository.fetch_one")
    def test_fashion_filters_are_parameterized_and_mapped(self, fetch_one, fetch_all):
        fetch_one.return_value = {"total": 1}
        fetch_all.side_effect = [
            [ARTICLE_ROW],
            [{"category": "Lolita", "category_slug": "lolita"}],
        ]

        result = self.repository.list_fashion(category="lolita", kind="coord", page=1)

        self.assertEqual(result["items"][0]["title"], "Coord de prueba")
        self.assertEqual(result["items"][0]["image"], "/media/fashion/coord-de-prueba/cover-v1.jpg")
        self.assertIsNone(result["featured"])
        count_query, count_params = fetch_one.call_args.args
        self.assertIn("e.category_slug = %(category)s", count_query)
        self.assertIn("e.kind = %(kind)s", count_query)
        self.assertEqual(count_params["category"], "lolita")
        self.assertEqual(count_params["kind"], "coord")

    @patch("content.repository.fetch_all")
    @patch("content.repository.fetch_one")
    def test_fashion_detail_excludes_unpublished_rows(self, fetch_one, fetch_all):
        fetch_one.side_effect = [dict(ARTICLE_ROW), {"ready": False}]
        fetch_all.return_value = []

        result = self.repository.get_fashion("coord-de-prueba")

        self.assertEqual(result["article"]["slug"], "coord-de-prueba")
        query, params = fetch_one.call_args_list[0].args
        self.assertIn("e.is_published = TRUE", query)
        self.assertIn("e.published_at <= NOW()", query)
        self.assertEqual(params["slug"], "coord-de-prueba")

    @patch("content.repository.fetch_all")
    @patch("content.repository.fetch_one")
    def test_missing_fashion_detail_returns_none(self, fetch_one, _fetch_all):
        fetch_one.return_value = None
        self.assertIsNone(self.repository.get_fashion("missing"))

    @patch("content.repository.fetch_all", return_value=[])
    @patch("content.repository.fetch_one", return_value=None)
    def test_empty_home_is_supported(self, _fetch_one, _fetch_all):
        self.assertEqual(self.repository.get_home(), {"hero": [], "featured": None})


class MockRepositoryTest(unittest.TestCase):
    def test_decora_guide_is_available_through_its_category(self):
        with app.test_request_context("/fashion"):
            result = MockContentRepository().list_fashion(category="decora")
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["kind"], "guide")


if __name__ == "__main__":
    unittest.main()
