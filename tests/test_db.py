import unittest
from unittest.mock import MagicMock, patch

from app import app
from content.db import fetch_one, get_connection
from content.errors import ContentError
from content.repository import repository_for_source


class DatabaseConnectionTest(unittest.TestCase):
    def test_connection_is_request_scoped_read_only_and_closed(self):
        connection = MagicMock()
        app.config.update(
            DATABASE_URL="postgresql://reader@db/harajuku",
            DATABASE_CONNECT_TIMEOUT=5,
        )
        with patch("psycopg.connect", return_value=connection) as connect:
            with app.app_context():
                self.assertIs(get_connection(), connection)
                self.assertIs(get_connection(), connection)
                connect.assert_called_once()
                self.assertEqual(connect.call_args.kwargs["options"], "-c default_transaction_read_only=on")
                self.assertTrue(connect.call_args.kwargs["autocommit"])
            connection.close.assert_called_once()

    def test_queries_use_parameters_and_dict_rows(self):
        connection = MagicMock()
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"title": "Artículo"}
        with patch("psycopg.connect", return_value=connection):
            with app.app_context():
                result = fetch_one("SELECT title FROM entries WHERE slug = %(slug)s", {"slug": "test"})
        self.assertEqual(result, {"title": "Artículo"})
        cursor.execute.assert_called_once_with(
            "SELECT title FROM entries WHERE slug = %(slug)s",
            {"slug": "test"},
        )

    def test_source_selector_does_not_fall_back(self):
        self.assertEqual(repository_for_source("mock").__class__.__name__, "MockContentRepository")
        self.assertEqual(repository_for_source("database").__class__.__name__, "PostgresContentRepository")
        with self.assertRaises(ContentError):
            repository_for_source("unknown")


if __name__ == "__main__":
    unittest.main()
