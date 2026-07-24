import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from server.workers.codex_cli import CodexCliWorker
from server.workers.claude_cli import ClaudeCliWorker
from server.workers.ollama_cli import OllamaCliWorker
from server.workers.config import (
    WorkerConfig,
    WorkerPathError,
    WorkerPathPolicy,
    allowed_roots_from_environment,
)
from server.workers.models import (
    WorkerAccessMode,
    WorkerAvailability,
    WorkerRequest,
    WorkerStatus,
)
from server.workers.registry import WorkerRegistry
from server.workers.subprocess_worker import (
    ProcessOutcome,
    redact_and_truncate,
    worker_subprocess_environment,
)


class FakeRunner:
    def __init__(self, outcome: ProcessOutcome | None = None) -> None:
        self.outcome = outcome or ProcessOutcome(exit_code=0)
        self.commands: list[tuple[str, ...]] = []
        self.on_run = None
        self.raise_timeout = False

    def __call__(self, command, cwd, timeout):
        command = tuple(command)
        self.commands.append(command)
        if command[-2:] == ("login", "status"):
            return ProcessOutcome(exit_code=0)
        if self.raise_timeout:
            raise subprocess.TimeoutExpired(command, timeout, output="partial")
        if self.on_run is not None:
            self.on_run(Path(cwd))
        return self.outcome


def codex_worker(root: Path, runner: FakeRunner, *, finder=lambda _: "/bin/codex"):
    return CodexCliWorker(
        command=("codex",),
        path_policy=WorkerPathPolicy((root.resolve(),)),
        output_limit=200,
        runner=runner,
        executable_finder=finder,
    )


def request(root: Path, mode: WorkerAccessMode = WorkerAccessMode.INSPECT):
    return WorkerRequest(
        task="inspect the architecture",
        working_directory=root,
        access_mode=mode,
        timeout_seconds=3,
        requested_worker="codex",
    )


def git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout


def initialize_git_repo(repo: Path) -> None:
    git(repo, "init", "--initial-branch=dev")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test")
    (repo / "note.txt").write_text("original\n", encoding="utf-8")
    git(repo, "add", "note.txt")
    git(repo, "commit", "-m", "initial")


class WorkerPathPolicyTests(unittest.TestCase):
    def test_empty_allowed_roots_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            policy = WorkerPathPolicy(())
            with self.assertRaises(WorkerPathError):
                policy.resolve_working_directory(tmpdir)

    def test_resolved_path_inside_allowed_root_is_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            repo = root / "repo"
            repo.mkdir()
            resolved = WorkerPathPolicy((root.resolve(),)).resolve_working_directory(
                repo
            )
            self.assertEqual(resolved, repo.resolve())

    def test_symlink_escape_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            allowed = base / "allowed"
            outside = base / "outside"
            allowed.mkdir()
            outside.mkdir()
            (allowed / "escape").symlink_to(outside, target_is_directory=True)
            policy = WorkerPathPolicy((allowed.resolve(),))
            with self.assertRaises(WorkerPathError):
                policy.resolve_working_directory(allowed / "escape")

    def test_broad_and_sensitive_roots_are_rejected_from_environment(self) -> None:
        with patch.dict(
            "os.environ",
            {"BLOB_ALLOWED_ROOTS": f"/,{Path.home()},{Path.home() / '.ssh'}"},
            clear=True,
        ):
            roots, errors = allowed_roots_from_environment()
        self.assertEqual(roots, ())
        self.assertEqual(len(errors), 3)

    def test_sensitive_parent_root_is_rejected(self) -> None:
        with patch.dict(
            "os.environ",
            {"BLOB_ALLOWED_ROOTS": str(Path.home() / ".local")},
            clear=True,
        ):
            roots, errors = allowed_roots_from_environment()
        self.assertEqual(roots, ())
        self.assertEqual(len(errors), 1)


class SubprocessWorkerTests(unittest.TestCase):
    def test_missing_executable_returns_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            runner = FakeRunner()
            result = codex_worker(root, runner, finder=lambda _: None).run(request(root))
        self.assertEqual(result.status, WorkerStatus.UNAVAILABLE)
        self.assertIn("executable not found", result.summary)

    def test_successful_inspect_uses_read_only_cli_and_safe_display(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            event = {
                "type": "item.completed",
                "item": {"type": "agent_message", "text": "Architecture checked."},
            }
            runner = FakeRunner(ProcessOutcome(exit_code=0, stdout=json.dumps(event)))
            result = codex_worker(root, runner).run(request(root))

        self.assertEqual(result.status, WorkerStatus.SUCCEEDED)
        self.assertEqual(result.summary, "Architecture checked.")
        worker_command = runner.commands[-1]
        self.assertIn("read-only", worker_command)
        self.assertIn("--ask-for-approval", worker_command)
        self.assertNotIn("inspect the architecture", result.command_display)
        self.assertEqual(result.command_display[-1], "<task>")

    def test_failed_process_is_not_reported_as_completed(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            runner = FakeRunner(ProcessOutcome(exit_code=2, stderr="boom"))
            result = codex_worker(root, runner).run(request(root))
        self.assertEqual(result.status, WorkerStatus.FAILED)
        self.assertEqual(result.exit_code, 2)
        self.assertIn("boom", result.summary)

    def test_timeout_preserves_partial_output_and_status(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            runner = FakeRunner()
            runner.raise_timeout = True
            result = codex_worker(root, runner).run(request(root))
        self.assertEqual(result.status, WorkerStatus.TIMED_OUT)
        self.assertIn("partial", result.stdout)
        self.assertIn("timed out", result.summary)

    def test_inspect_change_is_detected_and_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            runner = FakeRunner(ProcessOutcome(exit_code=0, stdout="done"))
            runner.on_run = lambda cwd: (cwd / "created.txt").write_text(
                "changed\n", encoding="utf-8"
            )
            result = codex_worker(root, runner).run(request(root))
        self.assertEqual(result.status, WorkerStatus.FAILED)
        self.assertEqual(result.files_changed, ("created.txt",))
        self.assertIn("read-only", result.stderr)

    def test_inspect_empty_directory_creation_is_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            runner = FakeRunner(ProcessOutcome(exit_code=0, stdout="done"))
            runner.on_run = lambda cwd: (cwd / "empty-directory").mkdir()
            result = codex_worker(root, runner).run(request(root))
        self.assertEqual(result.status, WorkerStatus.FAILED)
        self.assertIn("empty-directory/", result.files_changed)

    def test_workspace_symlink_escape_is_blocked_before_auth_or_worker_start(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            root = base / "root"
            outside = base / "outside"
            root.mkdir()
            outside.mkdir()
            (root / "escape").symlink_to(outside, target_is_directory=True)
            runner = FakeRunner()
            result = codex_worker(root, runner).run(request(root))
        self.assertEqual(result.status, WorkerStatus.BLOCKED)
        self.assertIn("symlinks", result.summary)
        self.assertEqual(runner.commands, [])

    def test_edit_requires_clean_git_and_reports_changed_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            initialize_git_repo(repo)
            runner = FakeRunner(ProcessOutcome(exit_code=0, stdout="edited"))
            runner.on_run = lambda cwd: (cwd / "note.txt").write_text(
                "updated\n", encoding="utf-8"
            )
            result = codex_worker(repo, runner).run(
                request(repo, WorkerAccessMode.EDIT)
            )
        self.assertEqual(result.status, WorkerStatus.SUCCEEDED)
        self.assertEqual(result.files_changed, ("note.txt",))

    def test_dirty_git_tree_blocks_edit_before_worker_starts(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            initialize_git_repo(repo)
            (repo / "note.txt").write_text("dirty\n", encoding="utf-8")
            runner = FakeRunner()
            result = codex_worker(repo, runner).run(
                request(repo, WorkerAccessMode.EDIT)
            )
        self.assertEqual(result.status, WorkerStatus.BLOCKED)
        self.assertIn("clean", result.summary)
        self.assertEqual(len(runner.commands), 1)  # authentication probe only

    def test_edit_requires_the_approved_directory_to_be_the_git_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            initialize_git_repo(repo)
            subdirectory = repo / "nested"
            subdirectory.mkdir()
            git(repo, "add", "nested")
            runner = FakeRunner()
            result = codex_worker(repo, runner).run(
                request(subdirectory, WorkerAccessMode.EDIT)
            )
        self.assertEqual(result.status, WorkerStatus.BLOCKED)
        self.assertIn("repository root", result.summary)

    def test_edit_rejects_first_commit_in_an_unborn_repository(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            git(repo, "init", "--initial-branch=dev")
            git(repo, "config", "user.email", "test@example.com")
            git(repo, "config", "user.name", "Test")
            runner = FakeRunner(ProcessOutcome(exit_code=0, stdout="committed"))

            def make_commit(cwd: Path) -> None:
                (cwd / "first.txt").write_text("first\n", encoding="utf-8")
                git(cwd, "add", "first.txt")
                git(cwd, "commit", "-m", "forbidden")

            runner.on_run = make_commit
            result = codex_worker(repo, runner).run(
                request(repo, WorkerAccessMode.EDIT)
            )
        self.assertEqual(result.status, WorkerStatus.FAILED)
        self.assertIn("Git HEAD", result.stderr)

    def test_execute_mode_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            runner = FakeRunner()
            result = codex_worker(root, runner).run(
                request(root, WorkerAccessMode.EXECUTE)
            )
        self.assertEqual(result.status, WorkerStatus.BLOCKED)
        self.assertIn("allowlisted", result.summary)
        self.assertEqual(runner.commands, [])

    def test_output_is_redacted_before_bounded_storage(self) -> None:
        value = "API_KEY=supersecret\nAuthorization: Bearer tokenvalue\n" + "x" * 500
        cleaned = redact_and_truncate(value, 120)
        self.assertNotIn("supersecret", cleaned)
        self.assertNotIn("tokenvalue", cleaned)
        self.assertIn("[REDACTED]", cleaned)
        self.assertLessEqual(len(cleaned), 120)

    def test_subprocess_environment_strips_unrelated_secrets_and_auth_sockets(self) -> None:
        with patch.dict(
            "os.environ",
            {
                "PATH": "/usr/bin",
                "HOME": "/home/example",
                "OPENAI_API_KEY": "secret",
                "DATABASE_URL": "postgres://secret",
                "SSH_AUTH_SOCK": "/tmp/agent.sock",
                "HTTPS_PROXY": "https://name:secret@example.test",
            },
            clear=True,
        ):
            environment = worker_subprocess_environment()
        self.assertEqual(environment["PATH"], "/usr/bin")
        self.assertEqual(environment["HOME"], "/home/example")
        self.assertNotIn("OPENAI_API_KEY", environment)
        self.assertNotIn("DATABASE_URL", environment)
        self.assertNotIn("SSH_AUTH_SOCK", environment)
        self.assertNotIn("HTTPS_PROXY", environment)


class RegistryTests(unittest.TestCase):
    def test_requested_and_default_worker_selection_are_explicit(self) -> None:
        class FakeWorker:
            def __init__(self, name):
                self.name = name
                self.description = name

            def availability(self):
                return WorkerAvailability(self.name, True, True, True, "ready")

            def run(self, request):
                raise AssertionError("not used")

        registry = WorkerRegistry(default_worker="codex")
        registry.register(FakeWorker("codex"))
        registry.register(FakeWorker("claude"))
        self.assertEqual(registry.select().name, "codex")
        self.assertEqual(registry.select("claude").name, "claude")
        self.assertIsNone(registry.select("missing"))


class ProviderAdapterTests(unittest.TestCase):
    def test_claude_inspect_uses_json_plan_mode_and_read_only_tools(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            runner = FakeRunner(
                ProcessOutcome(
                    exit_code=0,
                    stdout=json.dumps({"result": "Design reviewed."}),
                )
            )
            worker = ClaudeCliWorker(
                command=("claude",),
                path_policy=WorkerPathPolicy((root.resolve(),)),
                output_limit=1000,
                max_turns=7,
                runner=runner,
                executable_finder=lambda _: "/bin/claude",
            )
            result = worker.run(request(root))
        self.assertEqual(result.status, WorkerStatus.SUCCEEDED)
        self.assertEqual(result.summary, "Design reviewed.")
        command = runner.commands[-1]
        self.assertIn("plan", command)
        self.assertIn("Read,Glob,Grep", command)
        self.assertIn("--no-session-persistence", command)
        self.assertIn("--strict-mcp-config", command)

    def test_claude_auth_probe_reports_installed_but_unavailable(self) -> None:
        class UnauthenticatedRunner(FakeRunner):
            def __call__(self, command, cwd, timeout):
                self.commands.append(tuple(command))
                return ProcessOutcome(exit_code=1)

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            worker = ClaudeCliWorker(
                command=("claude",),
                path_policy=WorkerPathPolicy((root.resolve(),)),
                output_limit=1000,
                max_turns=7,
                runner=UnauthenticatedRunner(),
                executable_finder=lambda _: "/bin/claude",
            )
            availability = worker.availability()
        self.assertFalse(availability.available)
        self.assertTrue(availability.installed)
        self.assertFalse(availability.authenticated)
        self.assertNotIn("@", availability.detail)

    def test_ollama_is_inspect_only_and_never_claims_edits(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            runner = FakeRunner(ProcessOutcome(exit_code=0, stdout="reviewed"))
            worker = OllamaCliWorker(
                command=(),
                model="coder-model",
                path_policy=WorkerPathPolicy((root.resolve(),)),
                output_limit=1000,
                runner=runner,
                executable_finder=lambda _: "/bin/ollama",
            )
            inspect_result = worker.run(request(root))
            edit_result = worker.run(request(root, WorkerAccessMode.EDIT))
        self.assertEqual(inspect_result.status, WorkerStatus.SUCCEEDED)
        self.assertIn("coder-model", runner.commands[-1])
        self.assertEqual(edit_result.status, WorkerStatus.BLOCKED)
        self.assertIn("inspect-only", edit_result.summary)


class WorkerConfigTests(unittest.TestCase):
    def test_environment_defaults_are_local_and_approval_strict(self) -> None:
        with patch.dict("os.environ", {}, clear=True):
            config = WorkerConfig.from_environment()
        self.assertEqual(config.blob_mode, "local")
        self.assertEqual(config.allowed_roots, ())
        self.assertTrue(config.require_approval_for_writes)
        self.assertTrue(config.require_approval_for_execution)


if __name__ == "__main__":
    unittest.main()
