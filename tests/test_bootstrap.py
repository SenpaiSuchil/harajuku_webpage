import unittest
from pathlib import Path

from scripts.bootstrap_db import prepare_roles

ROOT = Path(__file__).resolve().parents[1]


class RoleCursor:
    def __init__(self, existing_roles=()):
        self.existing_roles = set(existing_roles)
        self.calls = []
        self.selected_role = None

    def execute(self, query, params=None):
        text = query.as_string() if hasattr(query, "as_string") else query
        self.calls.append((text, params))
        if text.startswith("SELECT 1 FROM pg_roles"):
            self.selected_role = params[0]

    def fetchone(self):
        if self.selected_role in self.existing_roles:
            return (1,)
        return None


class BootstrapTests(unittest.TestCase):
    def test_role_passwords_are_sql_literals_not_server_parameters(self):
        cursor = RoleCursor()
        reader_password = "reader'password-123456"
        admin_password = "admin-password-1234567"
        prepare_roles(cursor, reader_password, admin_password, "postgres")

        password_calls = [call for call in cursor.calls if " PASSWORD " in call[0]]
        self.assertEqual(len(password_calls), 2)
        self.assertTrue(all(params is None for _, params in password_calls))
        self.assertIn('CREATE ROLE "harajuku_reader"', password_calls[0][0])
        self.assertIn("reader''password-123456", password_calls[0][0])
        self.assertNotIn(reader_password, password_calls[0][0])

    def test_existing_role_is_updated_without_downgrading_current_user_early(self):
        cursor = RoleCursor({"harajuku_reader"})
        prepare_roles(cursor, "reader-password-123456", "admin-password-1234567", "harajuku_reader")
        statements = [text for text, _ in cursor.calls]

        self.assertTrue(any(text.startswith('ALTER ROLE "harajuku_reader" WITH LOGIN PASSWORD') for text in statements))
        self.assertTrue(any(text.startswith('CREATE ROLE "harajuku_admin"') for text in statements))
        self.assertFalse(any(
            text.startswith('ALTER ROLE "harajuku_reader" WITH INHERIT NOSUPERUSER')
            for text in statements
        ))

    def test_schema_transfers_function_ownership_before_tables(self):
        schema = (ROOT / "init-db.sql").read_text(encoding="utf-8")
        function_owner = schema.index("ALTER FUNCTION update_updated_at_column() OWNER TO harajuku_admin;")
        table_owner = schema.index("ALTER TABLE media_assets OWNER TO harajuku_admin;")
        self.assertLess(function_owner, table_owner)


if __name__ == "__main__":
    unittest.main()
