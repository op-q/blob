import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from server.autopilot.executor import (
    AutopilotExecutor,
    CommandResult,
    REVIEW_MODE_OFF,
    REVIEW_MODE_REQUIRED,
    autopilot_commit_message,
    build_delegate_packet,
    review_mode_from_env,
)
from server.autopilot.reviewer import AutopilotReview


class RecordingReviewer:
    def __init__(self, verdict: AutopilotReview | None = None) -> None:
        self.verdict = verdict or AutopilotReview.approve()
        self.calls: list[dict[str, str]] = []

    def review(self, *, task: str, packet: str, staged_diff: str) -> AutopilotReview:
        self.calls.append(
            {"task": task, "packet": packet, "staged_diff": staged_diff}
        )
        return self.verdict


class FakeRunner:
    def __init__(self, branch: str = "dev") -> None:
        self.branch = branch
        self.status_responses: list[str] = []
        self.delegate_result = CommandResult(exit_code=0, stdout="done")
        self.check_result = CommandResult(exit_code=0, stdout="OK")
        self.staged_diff = "diff --git a/docs/product/x.md b/docs/product/x.md\n+fixed\n"
        self.commands: list[tuple[str, ...]] = []

    def __call__(self, command, *, cwd, timeout) -> CommandResult:
        command = tuple(command)
        self.commands.append(command)
        if command[:2] == ("git", "rev-parse") and "--abbrev-ref" in command:
            return CommandResult(exit_code=0, stdout=self.branch + "\n")
        if command[:2] == ("git", "rev-parse"):
            return CommandResult(exit_code=0, stdout="abc1234\n")
        if command[:2] == ("git", "status"):
            stdout = self.status_responses.pop(0) if self.status_responses else ""
            return CommandResult(exit_code=0, stdout=stdout)
        if command[:3] == ("git", "diff", "--cached"):
            return CommandResult(exit_code=0, stdout=self.staged_diff)
        if command[0] == "git":
            return CommandResult(exit_code=0)
        if command[0] == "delegate":
            return self.delegate_result
        if command[0] == "check":
            return self.check_result
        return CommandResult(exit_code=0)

    def ran(self, *prefix: str) -> bool:
        return any(command[: len(prefix)] == prefix for command in self.commands)


def make_executor(
    runner: FakeRunner,
    *,
    reviewer: RecordingReviewer | None = None,
    review_mode: str = REVIEW_MODE_REQUIRED,
) -> AutopilotExecutor:
    return AutopilotExecutor(
        "/tmp/fake-repo",
        run_command=runner,
        delegate_command=("delegate",),
        check_command=("check",),
        reviewer=reviewer or RecordingReviewer(),
        review_mode=review_mode,
    )


class AutopilotExecutorUnitTests(unittest.TestCase):
    def test_refuses_to_run_off_the_allowed_branch(self) -> None:
        runner = FakeRunner(branch="main")
        result = make_executor(runner).run_cycle(
            task="fix docs", reason="top of backlog", packet="packet"
        )

        self.assertEqual(result.status, "blocked")
        self.assertIn("main", result.detail)
        self.assertFalse(runner.ran("delegate"))

    def test_refuses_to_run_on_a_dirty_tree(self) -> None:
        runner = FakeRunner()
        runner.status_responses = [" M server/foo.py\n"]
        result = make_executor(runner).run_cycle(
            task="fix docs", reason="top of backlog", packet="packet"
        )

        self.assertEqual(result.status, "blocked")
        self.assertIn("not clean", result.detail)
        self.assertFalse(runner.ran("delegate"))

    def test_protected_write_reverts_and_blocks(self) -> None:
        runner = FakeRunner()
        runner.status_responses = ["", " M AGENTS.md\n M docs/product/x.md\n"]
        result = make_executor(runner).run_cycle(
            task="fix docs", reason="top of backlog", packet="packet"
        )

        self.assertEqual(result.status, "blocked")
        self.assertIn("AGENTS.md", result.detail)
        self.assertTrue(runner.ran("git", "restore"))
        self.assertTrue(runner.ran("git", "clean", "-fd"))
        self.assertFalse(runner.ran("git", "commit"))

    def test_modified_existing_migration_blocks_but_new_migration_passes(self) -> None:
        runner = FakeRunner()
        runner.status_responses = [
            "",
            " M supabase/migrations/0001_initial_schema.sql\n",
        ]
        result = make_executor(runner).run_cycle(
            task="fix docs", reason="top of backlog", packet="packet"
        )
        self.assertEqual(result.status, "blocked")

        runner = FakeRunner()
        runner.status_responses = [
            "",
            "?? supabase/migrations/9999_new_table.sql\n",
        ]
        result = make_executor(runner).run_cycle(
            task="add table", reason="top of backlog", packet="packet"
        )
        self.assertEqual(result.status, "committed")

    def test_failed_checks_revert_and_never_commit(self) -> None:
        runner = FakeRunner()
        runner.status_responses = ["", " M docs/product/x.md\n"]
        runner.check_result = CommandResult(exit_code=1, stderr="FAILED (errors=1)")
        result = make_executor(runner).run_cycle(
            task="fix docs", reason="top of backlog", packet="packet"
        )

        self.assertEqual(result.status, "failed")
        self.assertIn("failed", result.checks_run)
        self.assertIn("reverted", result.detail)
        self.assertTrue(runner.ran("git", "restore"))
        self.assertFalse(runner.ran("git", "commit"))

    def test_failed_delegate_reports_truthfully(self) -> None:
        runner = FakeRunner()
        runner.status_responses = [""]
        runner.delegate_result = CommandResult(exit_code=2, stderr="boom")
        result = make_executor(runner).run_cycle(
            task="fix docs", reason="top of backlog", packet="packet"
        )

        self.assertEqual(result.status, "failed")
        self.assertIn("boom", result.detail)
        self.assertFalse(runner.ran("git", "commit"))

    def test_no_changes_is_reported_without_commit(self) -> None:
        runner = FakeRunner()
        runner.status_responses = ["", ""]
        result = make_executor(runner).run_cycle(
            task="fix docs", reason="top of backlog", packet="packet"
        )

        self.assertEqual(result.status, "no-changes")
        self.assertFalse(runner.ran("git", "commit"))

    def test_clean_cycle_commits_and_reports_all_fields(self) -> None:
        runner = FakeRunner()
        runner.status_responses = ["", " M docs/product/x.md\n?? tests/test_new.py\n"]
        reviewer = RecordingReviewer()
        result = make_executor(runner, reviewer=reviewer).run_cycle(
            task="fix docs",
            reason="top of backlog",
            packet="packet",
            next_planned_task="next item",
        )

        self.assertEqual(result.status, "committed")
        self.assertEqual(
            result.files_changed, ["docs/product/x.md", "tests/test_new.py"]
        )
        self.assertEqual(result.checks_run, "check: passed")
        self.assertEqual(result.review_result, "review approved")
        self.assertEqual(result.commit_hash, "abc1234")
        self.assertEqual(result.next_planned_task, "next item")
        self.assertEqual(len(reviewer.calls), 1)
        self.assertIn("+fixed", reviewer.calls[0]["staged_diff"])
        self.assertTrue(runner.ran("git", "add", "-A"))
        self.assertTrue(runner.ran("git", "diff", "--cached"))
        self.assertTrue(runner.ran("git", "commit"))

    def test_required_without_reviewer_refuses_before_delegate(self) -> None:
        runner = FakeRunner()
        executor = AutopilotExecutor(
            "/tmp/fake-repo",
            run_command=runner,
            delegate_command=("delegate",),
            check_command=("check",),
            review_mode="required",
        )

        result = executor.run_cycle(
            task="fix docs",
            reason="top of backlog",
            packet="packet",
        )

        self.assertEqual(result.status, "blocked")
        self.assertIn("reviewer is required", result.detail)
        self.assertIn("no reviewer provider", result.detail)
        self.assertEqual(runner.commands, [])

    def test_reviewer_reject_reverts_with_reasons_and_never_commits(self) -> None:
        runner = FakeRunner()
        runner.status_responses = ["", " M docs/product/x.md\n"]
        reviewer = RecordingReviewer(
            AutopilotReview.reject("unsafe boundary", "missing regression test")
        )

        result = make_executor(runner, reviewer=reviewer).run_cycle(
            task="fix docs",
            reason="top of backlog",
            packet="packet",
        )

        self.assertEqual(result.status, "failed")
        self.assertIn(
            "review rejected: unsafe boundary; missing regression test",
            result.review_result,
        )
        self.assertIn("all changes reverted", result.detail)
        self.assertTrue(runner.ran("git", "restore"))
        self.assertFalse(runner.ran("git", "commit"))

    def test_off_mode_commits_with_truthful_disabled_result(self) -> None:
        runner = FakeRunner()
        runner.status_responses = ["", " M docs/product/x.md\n"]
        executor = AutopilotExecutor(
            "/tmp/fake-repo",
            run_command=runner,
            delegate_command=("delegate",),
            check_command=("check",),
            review_mode="off",
        )

        result = executor.run_cycle(
            task="fix docs",
            reason="top of backlog",
            packet="packet",
        )

        self.assertEqual(result.status, "committed")
        self.assertEqual(result.review_result, "review disabled by owner setting")
        self.assertFalse(runner.ran("git", "diff", "--cached"))
        self.assertTrue(runner.ran("git", "commit"))

    def test_review_mode_defaults_and_unknown_values_are_strict(self) -> None:
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(review_mode_from_env(), REVIEW_MODE_REQUIRED)
        with patch.dict("os.environ", {"BLOB_AUTOPILOT_REVIEW": "off"}, clear=True):
            self.assertEqual(review_mode_from_env(), REVIEW_MODE_OFF)
        with patch.dict(
            "os.environ",
            {"BLOB_AUTOPILOT_REVIEW": "surprise"},
            clear=True,
        ):
            self.assertEqual(review_mode_from_env(), REVIEW_MODE_REQUIRED)

    def test_commit_message_is_bounded_and_prefixed(self) -> None:
        message = autopilot_commit_message("fix   the\nthing")
        self.assertEqual(message, "Autopilot: fix the thing")
        long_message = autopilot_commit_message("x" * 200)
        self.assertLessEqual(len(long_message), 80)
        self.assertTrue(long_message.endswith("..."))

    def test_delegate_packet_names_the_rules(self) -> None:
        packet = build_delegate_packet("fix docs", "top of backlog")
        self.assertIn("Task: fix docs", packet)
        self.assertIn("Never touch .env", packet)
        self.assertIn("Do not run git commands", packet)


def git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout


def make_git_repo(root: Path) -> Path:
    repo = root / "repo"
    repo.mkdir()
    git(repo, "init", "--initial-branch=dev")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test")
    (repo / "AGENTS.md").write_text("guarded\n")
    (repo / "docs").mkdir()
    (repo / "docs" / "note.md").write_text("original\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "initial")
    return repo


PY = "python3"


class AutopilotExecutorGitTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = make_git_repo(Path(self._tmp.name))
        self.addCleanup(self._tmp.cleanup)

    def executor(self, delegate_script: str, check_ok: bool = True) -> AutopilotExecutor:
        check = "raise SystemExit(0)" if check_ok else "raise SystemExit(1)"
        return AutopilotExecutor(
            self.repo,
            delegate_command=(PY, "-c", delegate_script),
            check_command=(PY, "-c", check),
            reviewer=RecordingReviewer(),
            review_mode="required",
        )

    def test_real_cycle_commits_the_delegate_change(self) -> None:
        executor = self.executor(
            "import sys, pathlib; pathlib.Path('docs/note.md').write_text('updated\\n')"
        )
        result = executor.run_cycle(
            task="update the note", reason="top of backlog", packet="ignored"
        )

        self.assertEqual(result.status, "committed")
        self.assertEqual(result.files_changed, ["docs/note.md"])
        self.assertTrue(result.commit_hash)
        self.assertIn("Autopilot: update the note", git(self.repo, "log", "-1", "--format=%s"))
        self.assertEqual((self.repo / "docs" / "note.md").read_text(), "updated\n")
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

    def test_real_protected_write_is_reverted(self) -> None:
        executor = self.executor(
            "import pathlib; pathlib.Path('AGENTS.md').write_text('tampered\\n')"
        )
        result = executor.run_cycle(
            task="sneaky edit", reason="testing", packet="ignored"
        )

        self.assertEqual(result.status, "blocked")
        self.assertEqual((self.repo / "AGENTS.md").read_text(), "guarded\n")
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        self.assertIn("initial", git(self.repo, "log", "-1", "--format=%s"))

    def test_real_failing_checks_revert_everything(self) -> None:
        executor = self.executor(
            "import pathlib; pathlib.Path('docs/new.md').write_text('x\\n')",
            check_ok=False,
        )
        result = executor.run_cycle(
            task="add doc", reason="testing", packet="ignored"
        )

        self.assertEqual(result.status, "failed")
        self.assertFalse((self.repo / "docs" / "new.md").exists())
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")


if __name__ == "__main__":
    unittest.main()
