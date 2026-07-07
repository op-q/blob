import unittest

from server.autopilot.guardrails import (
    ProtectedOperationError,
    ProtectedPathError,
    assert_git_operation_allowed,
    assert_write_allowed,
    is_protected_path,
)


class AutopilotGuardrailTests(unittest.TestCase):
    def test_never_touch_paths_are_protected(self) -> None:
        protected = [
            ".env",
            ".env.local",
            "AGENTS.md",
            "docs/product/autopilot.md",
            "supabase/migrations/0001_initial_schema.sql",
            "fly.toml",
            "Dockerfile",
            ".github/workflows/ci.yml",
            "server/billing/checkout.py",
            "server/auth/supabase.py",
            "docs/private/secrets.md",
        ]

        for path in protected:
            with self.subTest(path=path):
                self.assertTrue(is_protected_path(path))

    def test_normal_paths_are_allowed(self) -> None:
        allowed = [
            "server/assistant_api/foo.py",
            "tests/test_autopilot_guardrails.py",
            "docs/product/x.md",
            "supabase/migrations/9999_new_autopilot_activity.sql",
        ]

        for path in allowed:
            with self.subTest(path=path):
                self.assertFalse(is_protected_path(path))

    def test_assert_write_allowed_rejects_protected_paths(self) -> None:
        with self.assertRaises(ProtectedPathError):
            assert_write_allowed(["server/assistant_api/runtime.py", ".env"])

    def test_assert_write_allowed_accepts_normal_paths(self) -> None:
        assert_write_allowed(["server/assistant_api/runtime.py", "tests/test_runtime.py"])

    def test_destructive_git_operations_are_rejected(self) -> None:
        blocked = [
            ["git", "push", "--force"],
            ["git", "push", "-f"],
            ["git", "reset", "--hard"],
            ["git", "branch", "-D", "dev"],
            ["git", "checkout", "main"],
            ["git", "switch", "main"],
            ["git", "rebase", "main"],
        ]

        for command in blocked:
            with self.subTest(command=command):
                with self.assertRaises(ProtectedOperationError):
                    assert_git_operation_allowed(command)

    def test_normal_git_operations_are_allowed(self) -> None:
        assert_git_operation_allowed(["git", "status", "--short"])
        assert_git_operation_allowed(["git", "commit", "-m", "Local change"])


if __name__ == "__main__":
    unittest.main()
