import unittest
from pathlib import Path


class TrialAccessMigrationTests(unittest.TestCase):
    def test_trial_starts_from_email_confirmation_and_cannot_reset(self) -> None:
        migration = Path(
            "supabase/migrations/0016_email_verified_trial.sql"
        ).read_text(encoding="utf-8")

        self.assertIn("trial_started_at", migration)
        self.assertIn("new.email_confirmed_at + interval '3 days'", migration)
        self.assertIn("after update of email_confirmed_at on auth.users", migration)
        self.assertIn("old.email_confirmed_at is null", migration)
        self.assertIn("existing_access.trial_started_at is null", migration)

    def test_unverified_accounts_have_no_trial_end(self) -> None:
        migration = Path(
            "supabase/migrations/0016_email_verified_trial.sql"
        ).read_text(encoding="utf-8")

        self.assertIn("when u.email_confirmed_at is null then null", migration)
        self.assertIn("when new.email_confirmed_at is null then null", migration)


if __name__ == "__main__":
    unittest.main()
