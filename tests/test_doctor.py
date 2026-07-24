import sqlite3
import tempfile
import unittest
from pathlib import Path

from server.assistant_api.doctor import build_setup_report, format_report
from server.storage import initialize_database


class DoctorTests(unittest.TestCase):
    def test_doctor_reports_zero_key_local_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "assistant.sqlite3"
            connection = sqlite3.connect(db_path)
            initialize_database(connection)
            connection.close()

            checks = build_setup_report(
                {},
                supabase_cli=None,
                database_path=db_path,
                migrations_path=Path("supabase/migrations"),
            )

        lines = [check.line() for check in checks]
        self.assertTrue(any("local core keys" in line and "[ok]" in line for line in lines))
        self.assertTrue(any("reasoning" in line and "[optional]" in line for line in lines))
        self.assertTrue(any("supabase db push" in line and "[missing]" in line for line in lines))

    def test_doctor_reports_supabase_push_ready_without_printing_secret_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "assistant.sqlite3"
            migrations_path = Path(tmpdir) / "migrations"
            migrations_path.mkdir()
            (migrations_path / "0001.sql").write_text("select 1;", encoding="utf-8")
            connection = sqlite3.connect(db_path)
            initialize_database(connection)
            connection.close()

            checks = build_setup_report(
                {
                    "SUPABASE_PROJECT_REF": "secret-ref",
                    "SUPABASE_ACCESS_TOKEN": "secret-token",
                    "SUPABASE_DB_PASSWORD": "secret-password",
                    "DATABASE_URL": "postgres://secret",
                },
                supabase_cli="/usr/bin/supabase",
                database_path=db_path,
                migrations_path=migrations_path,
            )

        report = format_report(checks)
        self.assertIn("[ok] supabase db push", report)
        self.assertNotIn("secret-token", report)
        self.assertNotIn("secret-password", report)

    def test_doctor_allows_direct_database_url_for_supabase_push(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "assistant.sqlite3"
            migrations_path = Path(tmpdir) / "migrations"
            migrations_path.mkdir()
            (migrations_path / "0001.sql").write_text("select 1;", encoding="utf-8")
            connection = sqlite3.connect(db_path)
            initialize_database(connection)
            connection.close()

            checks = build_setup_report(
                {
                    "DATABASE_URL": "postgresql://postgres:secret@db.real.supabase.co:5432/postgres",
                },
                supabase_cli="/usr/bin/npx",
                database_path=db_path,
                migrations_path=migrations_path,
            )

        report = format_report(checks)
        self.assertIn("[ok] supabase db push", report)
        self.assertIn("--db-url", report)
        self.assertNotIn("secret", report)

    def test_doctor_treats_supabase_placeholders_as_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "assistant.sqlite3"
            migrations_path = Path(tmpdir) / "migrations"
            migrations_path.mkdir()
            (migrations_path / "0001.sql").write_text("select 1;", encoding="utf-8")
            connection = sqlite3.connect(db_path)
            initialize_database(connection)
            connection.close()

            checks = build_setup_report(
                {
                    "DATABASE_URL": "postgresql://postgres:[password]@db.[project-ref].supabase.co:5432/postgres",
                    "SUPABASE_PROJECT_REF": "",
                    "SUPABASE_DB_PASSWORD": "",
                },
                supabase_cli="/usr/bin/npx",
                database_path=db_path,
                migrations_path=migrations_path,
            )

        report = format_report(checks)
        self.assertIn("[missing] supabase db push", report)
        self.assertIn("DATABASE_URL", report)

    def test_doctor_requires_self_hosted_owner_token_without_printing_it(self) -> None:
        missing = format_report(
            build_setup_report(
                {"BLOB_MODE": "self_hosted"},
                supabase_cli=None,
                database_path=Path("missing.sqlite3"),
            )
        )
        self.assertIn("[missing] self-hosted access", missing)

        token = "owner-secret-" + "x" * 32
        ready = format_report(
            build_setup_report(
                {
                    "BLOB_MODE": "self_hosted",
                    "BLOB_SELF_HOSTED_TOKEN": token,
                    "ASSISTANT_API_HOST": "0.0.0.0",
                },
                supabase_cli=None,
                database_path=Path("missing.sqlite3"),
            )
        )
        self.assertIn("[ok] self-hosted access", ready)
        self.assertIn("TLS reverse proxy", ready)
        self.assertNotIn(token, ready)

    def test_doctor_marks_missing_hosted_auth_as_required(self) -> None:
        report = format_report(
            build_setup_report(
                {"BLOB_MODE": "hosted"},
                supabase_cli=None,
                database_path=Path("missing.sqlite3"),
            )
        )
        self.assertIn("[missing] supabase auth", report)
        self.assertIn("routes fail closed", report)

    def test_doctor_accepts_legacy_anon_key_for_hosted_auth(self) -> None:
        report = format_report(
            build_setup_report(
                {
                    "BLOB_MODE": "hosted",
                    "SUPABASE_URL": "https://example.supabase.co",
                    "SUPABASE_ANON_KEY": "legacy-key",
                    "DATABASE_URL": "postgresql://example",
                },
                supabase_cli=None,
                database_path=Path("missing.sqlite3"),
            )
        )
        self.assertIn("[ok] supabase auth", report)


if __name__ == "__main__":
    unittest.main()
