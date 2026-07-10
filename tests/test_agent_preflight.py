import subprocess
import sys
import unittest
from unittest import mock

from scripts import agent_preflight
from server.autopilot.guardrails import is_protected_path, normalize_repo_path


def collect_records():
    records = []

    def record(level, message):
        records.append((level, message))

    return records, record


class AgentPreflightTests(unittest.TestCase):
    def test_topic_branch_is_allowed_and_missing_upstream_warns(self) -> None:
        records, record = collect_records()

        def fake_git_output(args):
            if args[:3] == ["rev-parse", "--abbrev-ref", "HEAD"]:
                return "fix/branch-policy\n"
            if args[:2] == ["worktree", "list"]:
                return f"{agent_preflight.REPO_ROOT} abc123 [fix/branch-policy]\n"
            if args[0] == "for-each-ref":
                return ""
            self.fail(f"unexpected git command: {args}")

        with mock.patch.object(agent_preflight, "git_output", side_effect=fake_git_output):
            agent_preflight.check_branch_hygiene(record)

        self.assertFalse(any(level == agent_preflight.FAIL for level, _ in records))
        self.assertTrue(any("no upstream" in message for _, message in records))

    def test_main_branch_fails_preflight(self) -> None:
        records, record = collect_records()

        def fake_git_output(args):
            if args[:3] == ["rev-parse", "--abbrev-ref", "HEAD"]:
                return "main\n"
            if args[:2] == ["worktree", "list"]:
                return f"{agent_preflight.REPO_ROOT} abc123 [main]\n"
            if args[0] == "for-each-ref":
                return "origin/main\n"
            if args[0] == "log":
                return ""
            self.fail(f"unexpected git command: {args}")

        with mock.patch.object(agent_preflight, "git_output", side_effect=fake_git_output):
            agent_preflight.check_branch_hygiene(record)

        self.assertTrue(any(level == agent_preflight.FAIL for level, _ in records))

    def test_nested_worktree_fails_preflight(self) -> None:
        records, record = collect_records()
        nested = agent_preflight.REPO_ROOT / ".agents" / "worktrees" / "task"

        def fake_git_output(args):
            if args[:3] == ["rev-parse", "--abbrev-ref", "HEAD"]:
                return "dev\n"
            if args[:2] == ["worktree", "list"]:
                return (
                    f"{agent_preflight.REPO_ROOT} abc123 [dev]\n"
                    f"{nested} def456 [fix/task]\n"
                )
            if args[0] == "for-each-ref":
                return "origin/dev\n"
            if args[0] == "log":
                return ""
            self.fail(f"unexpected git command: {args}")

        with mock.patch.object(agent_preflight, "git_output", side_effect=fake_git_output):
            agent_preflight.check_branch_hygiene(record)

        self.assertTrue(
            any("inside the repository" in message for _, message in records)
        )

    def test_collect_changed_paths_keeps_both_sides_of_renames(self) -> None:
        status = (
            "R  AGENTS.md -> docs/AGENTS.md\n"
            " M server/assistant_api/runtime.py\n"
            "?? tests/test_agent_preflight.py\n"
        )
        with mock.patch.object(agent_preflight, "git_output", return_value=status):
            paths = agent_preflight.collect_changed_paths()

        self.assertEqual(
            paths,
            [
                "AGENTS.md",
                "docs/AGENTS.md",
                "server/assistant_api/runtime.py",
                "tests/test_agent_preflight.py",
            ],
        )

    def test_protected_rename_old_side_fails(self) -> None:
        records, record = collect_records()

        agent_preflight.check_protected_paths(
            record,
            ["AGENTS.md", "docs/AGENTS.md"],
            [],
            is_protected_path,
            normalize_repo_path,
        )

        self.assertTrue(any(level == agent_preflight.FAIL for level, _ in records))
        self.assertTrue(any("AGENTS.md" in message for _, message in records))

    def test_owner_approved_paths_use_repo_path_normalization(self) -> None:
        records, record = collect_records()

        agent_preflight.check_protected_paths(
            record,
            ["AGENTS.md"],
            ["./AGENTS.md"],
            is_protected_path,
            normalize_repo_path,
        )

        self.assertFalse(any(level == agent_preflight.FAIL for level, _ in records))
        self.assertTrue(any(level == agent_preflight.WARN for level, _ in records))

    def test_git_output_raises_when_git_fails(self) -> None:
        completed = subprocess.CompletedProcess(
            ["git", "status"], 128, stdout="", stderr="fatal: not a repo"
        )
        with mock.patch("scripts.agent_preflight.subprocess.run", return_value=completed):
            with self.assertRaises(agent_preflight.SafetyCheckError) as error:
                agent_preflight.git_output(["status"])

        self.assertIn("git status failed", str(error.exception))
        self.assertIn("fatal: not a repo", str(error.exception))

    def test_main_returns_script_error_when_git_safety_check_cannot_run(self) -> None:
        with mock.patch.object(
            agent_preflight,
            "git_output",
            side_effect=agent_preflight.SafetyCheckError("git status failed"),
        ):
            with mock.patch.object(sys, "argv", ["agent_preflight.py", "--no-tests"]):
                with mock.patch("builtins.print"):
                    exit_code = agent_preflight.main()

        self.assertEqual(exit_code, 2)

    def test_unittest_timeout_is_reported_as_failure(self) -> None:
        records, record = collect_records()
        with mock.patch(
            "scripts.agent_preflight.subprocess.run",
            side_effect=subprocess.TimeoutExpired(["python", "-m", "unittest"], 600),
        ):
            summary = agent_preflight.run_test_suite(record)

        self.assertEqual(summary, "unittest discover timed out after 600s")
        self.assertTrue(any(level == agent_preflight.FAIL for level, _ in records))

    def test_typecheck_timeout_is_reported_as_failure(self) -> None:
        records, record = collect_records()
        with mock.patch(
            "scripts.agent_preflight.subprocess.run",
            side_effect=subprocess.TimeoutExpired(["npm", "run", "check"], 900),
        ):
            summary = agent_preflight.maybe_run_typechecks(record, [], full=True)

        self.assertEqual(summary, "npm run check timed out")
        self.assertTrue(any(level == agent_preflight.FAIL for level, _ in records))

    def test_scripts_changes_without_tests_warn(self) -> None:
        records, record = collect_records()

        agent_preflight.check_paired_duties(
            record,
            ["scripts/agent_preflight.py", "docs/saves/current-handoff.md"],
        )

        self.assertTrue(
            any(
                "no tests/ change" in message
                for level, message in records
                if level == agent_preflight.WARN
            )
        )


if __name__ == "__main__":
    unittest.main()
