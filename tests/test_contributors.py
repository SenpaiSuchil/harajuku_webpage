import unittest
from pathlib import Path
from unittest.mock import patch

from app import app
from content import mocks
from content.contributors import (
    CONTRIBUTOR_ROLES, contributor_view, link_handle, linked_credit_views, social_url,
)
from content.media import media_url
from content.repository import PostgresContentRepository
from admin_panel.store import contributors_ddl

ROOT = Path(__file__).resolve().parents[1]

CONTRIBUTOR_ROW = {
    "slug": "ana-foto",
    "name": "Ana Foto",
    "roles": ["photography", "unknown-role"],
    "bio": "Fotos de calle.",
    "location": "Zapopan",
    "links": [
        {"platform": "instagram", "url": "https://instagram.com/ana.foto"},
        {"platform": "website", "url": "javascript:alert(1)"},
    ],
    "photo_bucket": "harajuku-public",
    "photo_key": "contributors/ana-foto/abc.jpg",
    "photo_alt": "Ana con su cámara",
}


class ContributorsPageTest(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True, CONTENT_SOURCE="mock", CONTENT_PER_PAGE=6)
        self.client = app.test_client()

    def test_page_lists_cards_with_roles_and_social_links(self):
        response = self.client.get("/colaboradores")
        self.assertEqual(response.status_code, 200)
        body = response.get_data(as_text=True)
        for person in mocks.CONTRIBUTORS:
            self.assertIn(f'id="{person["slug"]}"', body)
        self.assertIn('href="https://instagram.com/yuki_gdl"', body)
        self.assertIn('rel="noopener noreferrer"', body)
        self.assertIn("Colaboradores</a>", body)  # enlace en la navegación

    def test_role_filter(self):
        body = self.client.get("/colaboradores?role=makeup").get_data(as_text=True)
        self.assertIn('id="paola-mua"', body)
        self.assertNotIn('id="yuki-tanaka"', body)
        self.assertIn('aria-current="true">Maquillaje', body)

    def test_unknown_role_shows_empty_state(self):
        body = self.client.get("/colaboradores?role=astronauta").get_data(as_text=True)
        self.assertIn("Aún no hay colaboradores con este rol", body)

    def test_old_models_page_redirects_to_model_filter(self):
        response = self.client.get("/models")
        self.assertEqual(response.status_code, 301)
        self.assertTrue(response.headers["Location"].endswith("/colaboradores?role=model"))

    def test_article_credits_link_to_contributor_profiles(self):
        slug = mocks.FASHION_ARTICLES[0]["slug"]
        body = self.client.get(f"/fashion/{slug}").get_data(as_text=True)
        self.assertIn('href="/colaboradores/fotografo-gdl" class="credits-profile"', body)
        self.assertIn('href="/colaboradores/mariana-r"', body)

    def test_snap_cards_show_linked_credits(self):
        body = self.client.get("/snap").get_data(as_text=True)
        self.assertIn('class="snap-credits"', body)
        self.assertIn('href="/colaboradores/paola-mua"', body)

    def test_profile_lists_where_the_person_appears(self):
        response = self.client.get("/colaboradores/fotografo-gdl")
        self.assertEqual(response.status_code, 200)
        body = response.get_data(as_text=True)
        self.assertIn("Aparece en", body)
        self.assertIn(mocks.FASHION_ARTICLES[0]["title"], body)
        self.assertIn(mocks.SNAP_FEATURED["title"], body)
        self.assertIn('href="https://instagram.com/fotografo_gdl"', body)

    def test_cards_link_to_profiles_and_unknown_profile_is_404(self):
        body = self.client.get("/colaboradores").get_data(as_text=True)
        self.assertIn('href="/colaboradores/yuki-tanaka"', body)
        self.assertEqual(self.client.get("/colaboradores/no-existe").status_code, 404)


class ContributorViewTest(unittest.TestCase):
    def setUp(self):
        self.context = app.test_request_context("/")
        self.context.push()

    def tearDown(self):
        self.context.pop()

    def test_social_url_accepts_handles_and_urls_but_not_scripts(self):
        self.assertEqual(social_url("instagram", "@ana.foto"), "https://instagram.com/ana.foto")
        self.assertEqual(social_url("tiktok", "ana"), "https://www.tiktok.com/@ana")
        self.assertEqual(social_url("website", "ana.example.com"), "https://ana.example.com")
        self.assertEqual(social_url("x", "https://x.com/ana"), "https://x.com/ana")
        self.assertIsNone(social_url("website", "javascript:alert(1)"))
        self.assertIsNone(social_url("instagram", "dos palabras"))
        self.assertIsNone(social_url("myspace", "@ana"))
        self.assertEqual(link_handle("instagram", "https://instagram.com/ana.foto/"), "@ana.foto")
        self.assertEqual(link_handle("website", "https://www.ana.example.com/x"), "ana.example.com")

    def test_view_drops_unknown_roles_and_unsafe_links(self):
        view = contributor_view(CONTRIBUTOR_ROW, media_url)
        self.assertEqual(view["roles"], [CONTRIBUTOR_ROLES["photography"][0]])
        self.assertEqual([link["url"] for link in view["links"]], ["https://instagram.com/ana.foto"])
        self.assertEqual(view["image"], "/media/contributors/ana-foto/abc.jpg")
        self.assertEqual(view["image_alt"], "Ana con su cámara")

    def test_hidden_contributors_are_credited_without_profile_link(self):
        credits = linked_credit_views([
            {"role": "photography", "name": "Ana", "slug": "ana", "is_published": True},
            {"role": "model", "name": "Oculta", "slug": "oculta", "is_published": False},
        ], lambda slug: f"/p/{slug}")
        self.assertEqual([(c["role"], c["person"], c["url"]) for c in credits],
                         [("Fotos", "Ana", "/p/ana"), ("Modelo", "Oculta", None)])


class PostgresContributorsTest(unittest.TestCase):
    def setUp(self):
        self.context = app.test_request_context("/colaboradores")
        self.context.push()
        self.repository = PostgresContentRepository()

    def tearDown(self):
        self.context.pop()

    @patch("content.repository.fetch_all")
    @patch("content.repository.fetch_one")
    def test_only_published_rows_and_parameterized_role(self, fetch_one, fetch_all):
        fetch_one.side_effect = [{"ready": True}, {"total": 1}]
        fetch_all.return_value = [CONTRIBUTOR_ROW]
        content = self.repository.list_contributors(role="photography", page=1, per_page=12)
        self.assertEqual(content["items"][0]["name"], "Ana Foto")
        query, params = fetch_all.call_args.args
        self.assertIn("c.is_published = TRUE", query)
        self.assertIn("c.roles ? %(role)s", query)
        self.assertEqual(params["role"], "photography")

    @patch("content.repository.fetch_all")
    @patch("content.repository.fetch_one")
    def test_unknown_role_is_ignored_in_sql(self, fetch_one, fetch_all):
        fetch_one.side_effect = [{"ready": True}, {"total": 0}]
        fetch_all.return_value = []
        self.repository.list_contributors(role="x'; DROP TABLE contributors; --")
        query, params = fetch_all.call_args.args
        self.assertNotIn("role", params)
        self.assertNotIn("DROP", query)

    @patch("content.repository.fetch_all")
    @patch("content.repository.fetch_one")
    def test_profile_only_shows_published_person_and_content(self, fetch_one, fetch_all):
        fetch_one.side_effect = [{"ready": True}, {**CONTRIBUTOR_ROW, "id": 5}]
        snap_row = {"id": 9, "slug": "s", "title": "Sesión", "occurred_on": None, "location": None,
                    "photo_count": None, "cover_bucket": None, "cover_key": None, "cover_alt": None}
        fetch_all.side_effect = [[], [snap_row], [{"owner_id": 9, "role": "photography", "name": "Ana Foto",
                                                   "slug": "ana-foto", "is_published": True}]]
        content = self.repository.get_contributor("ana-foto")
        person_query, person_params = fetch_one.call_args_list[1].args
        self.assertIn("c.is_published = TRUE", person_query)
        self.assertEqual(person_params, {"slug": "ana-foto"})
        entries_query, entries_params = fetch_all.call_args_list[0].args
        self.assertIn("e.is_published = TRUE", entries_query)
        self.assertIn("entry_contributors", entries_query)
        self.assertEqual(entries_params, {"id": 5})
        self.assertIn("s.is_published = TRUE", fetch_all.call_args_list[1].args[0])
        links_query, links_params = fetch_all.call_args_list[2].args
        self.assertIn("= ANY(%(ids)s)", links_query)
        self.assertEqual(links_params, {"ids": [9]})
        self.assertEqual(content["snaps"][0]["credits"][0]["url"], "/colaboradores/ana-foto")

    @patch("content.repository.fetch_all")
    @patch("content.repository.fetch_one", return_value={"ready": False})
    def test_missing_table_shows_empty_page_instead_of_error(self, _fetch_one, fetch_all):
        content = self.repository.list_contributors()
        self.assertEqual(content["items"], [])
        fetch_all.assert_not_called()


class ContributorsSchemaTest(unittest.TestCase):
    def test_panel_ddl_is_the_block_from_init_sql_and_is_idempotent(self):
        ddl = contributors_ddl()
        self.assertIn(ddl, (ROOT / "init-db.sql").read_text(encoding="utf-8"))
        self.assertIn("CREATE TABLE IF NOT EXISTS contributors", ddl)
        self.assertIn("GRANT SELECT ON TABLE contributors TO harajuku_reader", ddl)
        self.assertIn("ON DELETE SET NULL", ddl)
        for table in ("entry_contributors", "snap_contributors"):
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", ddl)
            self.assertIn(f"ALTER TABLE {table} OWNER TO harajuku_admin", ddl)
        self.assertIn("GRANT SELECT ON TABLE entry_contributors, snap_contributors TO harajuku_reader", ddl)
        self.assertEqual(ddl.count("ON DELETE CASCADE"), 4)
        for statement in ("CREATE INDEX", "CREATE TABLE"):
            for line in ddl.splitlines():
                if line.startswith(statement):
                    self.assertIn("IF NOT EXISTS", line)

    def test_contributors_block_runs_after_reader_grants_are_reset(self):
        schema = (ROOT / "init-db.sql").read_text(encoding="utf-8")
        self.assertGreater(schema.index("-- BEGIN contributors"),
                           schema.index("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM harajuku_reader"))


if __name__ == "__main__":
    unittest.main()
