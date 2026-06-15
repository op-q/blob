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
        self.assertTrue(any("local server keys" in line and "[ok]" in line for line in lines))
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


if __name__ == "__main__":
    unittest.main()
