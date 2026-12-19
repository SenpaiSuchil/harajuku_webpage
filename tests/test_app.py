import unittest
from unittest.mock import patch

from app import app
from content import mocks
from content.errors import ContentError


class AppRoutesTest(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True, CONTENT_SOURCE="mock", CONTENT_PER_PAGE=2)
        self.client = app.test_client()

    def test_all_mock_pages_render(self):
        for path in (
            "/", "/fashion", "/beauty", "/vlog", "/snap", "/resources",
            "/magazine", "/colaboradores", "/contact", "/shoplist",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn(b"Harajuku", response.data)
                self.assertIn(b'class="skip-link"', response.data)
                self.assertNotIn(b"mock/logo.png", response.data)

    def test_all_fashion_details_render(self):
        articles = [mocks.FEATURED_ARTICLE, *mocks.FASHION_ARTICLES]
        for article in articles:
            with self.subTest(slug=article["slug"]):
                response = self.client.get(f"/fashion/{article['slug']}")
                self.assertEqual(response.status_code, 200)
                self.assertIn(article["title"], response.get_data(as_text=True))

    def test_unknown_routes_use_editorial_404(self):
        for path in ("/fashion/not-a-real-article", "/not-a-page"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 404)
                self.assertIn("no encontramos", response.get_data(as_text=True).lower())

    def test_fashion_filters_and_pagination(self):
        response = self.client.get("/fashion?category=lolita&kind=coord")
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Coord: Lolita clásico en el centro", html)
        self.assertIn("Coord: Sweet Lolita para cumpleaños", html)
        self.assertNotIn("Visual Kei: la subcultura", html)

        response = self.client.get("/fashion?category=decora")
        self.assertIn("Cómo empezar en Decora", response.get_data(as_text=True))

        response = self.client.get("/fashion?kind=guide")
        self.assertIn("Cómo empezar en Decora", response.get_data(as_text=True))

        response = self.client.get("/fashion?page=2")
        html = response.get_data(as_text=True)
        self.assertIn("aria-current=\"page\"", html)
        self.assertIn("Página 2 de 3", html)
        self.assertNotIn('<section class="featured-wrapper">', html)

    def test_invalid_filters_show_an_empty_state(self):
        response = self.client.get("/fashion?category=not-real&kind=coord")
        self.assertEqual(response.status_code, 200)
        self.assertIn("No hay artículos con estos filtros", response.get_data(as_text=True))

    def test_out_of_range_page_is_clamped(self):
        response = self.client.get("/fashion?page=999")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Página 3 de 3", response.get_data(as_text=True))

    def test_beauty_and_snap_pagination(self):
        beauty = self.client.get("/beauty?category=labiales")
        self.assertIn("Rom&amp;nd Juicy Lasting Tint", beauty.get_data(as_text=True))
        self.assertNotIn("Heroine Make", beauty.get_data(as_text=True))

        snap = self.client.get("/snap?page=2")
        self.assertNotIn("Snap Session #12", snap.get_data(as_text=True))
        self.assertIn("Página 2 de 3", snap.get_data(as_text=True))

    def test_security_headers_are_present(self):
        response = self.client.get("/")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "SAMEORIGIN")
        self.assertEqual(response.headers["Referrer-Policy"], "strict-origin-when-cross-origin")

    @patch("app.content_repository")
    def test_home_supports_empty_content_and_missing_featured_image(self, repository):
        repository.return_value.get_home.return_value = {"hero": [], "featured": None}
        response = self.client.get("/")
        self.assertIn("El archivo está tomando forma", response.get_data(as_text=True))

        repository.return_value.get_home.return_value = {
            "hero": [],
            "featured": {
                "title": "Artículo sin portada",
                "excerpt": "Extracto",
                "image": None,
                "image_alt": "Portada no disponible",
                "url": None,
                "label": "Nuevo",
            },
        }
        response = self.client.get("/")
        html = response.get_data(as_text=True)
        self.assertIn("media-fallback", html)
        self.assertNotIn('src="None"', html)

    @patch("app.content_repository", side_effect=ContentError("database unavailable"))
    def test_content_failure_returns_503_without_mock_fallback(self, _repository):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 503)
        self.assertIn("contenido no disponible", response.get_data(as_text=True).lower())


if __name__ == "__main__":
    unittest.main()
