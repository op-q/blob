import sqlite3
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

from server.assistant_api.worker_commands import WorkerCommandHandler
from server.storage import UserRecord, UserRepository, WorkerRepository, initialize_database
from server.storage.bootstrap import seed_worker_definitions
from server.workers.config import WorkerConfig
from server.workers.models import (
    WorkerAccessMode,
    WorkerAvailability,
    WorkerResult,
    WorkerRequest,
    WorkerStatus,
)
from server.workers.registry import WorkerRegistry


class FakeWorker:
    name = "codex"
    description = "fake"

    def __init__(self, status: WorkerStatus = WorkerStatus.SUCCEEDED) -> None:
        self.status = status
        self.requests = []

    def availability(self):
        return WorkerAvailability("codex", True, True, True, "ready")

    def run(self, request):
        self.requests.append(request)
        now = datetime.now(UTC)
        return WorkerResult(
            worker="codex",
            status=self.status,
            summary=("real result" if self.status == WorkerStatus.SUCCEEDED else "boom"),
            stdout="evidence",
            stderr=("failure evidence" if self.status != WorkerStatus.SUCCEEDED else ""),
            exit_code=(0 if self.status == WorkerStatus.SUCCEEDED else 2),
            files_changed=(),
            command_display=("codex", "exec", "<task>"),
            started_at=now,
            finished_at=now,
        )


def config(root: Path) -> WorkerConfig:
    return WorkerConfig(
        blob_mode="local",
        allowed_roots=(root.resolve(),),
        allowed_root_errors=(),
        default_worker="codex",
        default_access_mode=WorkerAccessMode.INSPECT,
        require_approval_for_writes=True,
        require_approval_for_execution=True,
        timeout_seconds=30,
        output_limit=1000,
        codex_command=("codex",),
        claude_command=("claude",),
        ollama_worker_command=(),
        ollama_worker_model="",
        claude_max_turns=5,
    )


class WorkerCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        initialize_database(self.connection)
        UserRepository(self.connection).upsert(UserRecord(id="user-1", display_name="O"))
        self.repository = WorkerRepository(self.connection)
        seed_worker_definitions(self.repository)
        self.worker = FakeWorker()
        self.registry = WorkerRegistry(default_worker="codex")
        self.registry.register(self.worker)
        self.handler = WorkerCommandHandler(
            config=config(self.root),
            registry=self.registry,
            repository=self.repository,
            user_id="user-1",
        )

    def test_inspect_runs_immediately_and_persists_result(self) -> None:
        response = self.handler.respond(
            f"/worker codex inspect {self.repo} explain architecture",
            f"/worker codex inspect {self.repo} explain architecture".lower(),
        )
        self.assertEqual(response.caption, "Worker finished")
        self.assertEqual(len(self.worker.requests), 1)
        records = self.repository.list_runs("user-1")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].status, "succeeded")
        self.assertEqual(records[0].task, "explain architecture")
        self.assertEqual(records[0].command_display[-1], "<task>")

        list_response = self.handler.respond("/worker runs", "/worker runs")
        self.assertIn(records[0].id, list_response.content)
        detail = self.handler.respond(
            f"/worker run {records[0].id}",
            f"/worker run {records[0].id}",
        )
        self.assertIn("real result", detail.content)

    def test_path_escape_is_blocked_and_recorded(self) -> None:
        outside = self.root.parent
        response = self.handler.respond(
            f"/worker codex inspect {outside} inspect",
            f"/worker codex inspect {outside} inspect".lower(),
        )
        self.assertEqual(response.caption, "Worker blocked")
        self.assertEqual(self.worker.requests, [])
        self.assertEqual(self.repository.list_runs("user-1")[0].status, "blocked")

    def test_edit_waits_for_approval_before_starting(self) -> None:
        response = self.handler.respond(
            f"/worker codex edit {self.repo} update file",
            f"/worker codex edit {self.repo} update file".lower(),
        )
        self.assertEqual(response.caption, "Worker approval")
        self.assertIn("I have not started it", response.speech)
        self.assertEqual(self.worker.requests, [])
        approval_id = next(iter(self.handler.pending_approvals))

        approved = self.handler.respond_to_approval(
            f"/approve {approval_id}",
            f"/approve {approval_id}",
        )
        self.assertEqual(approved.caption, "Worker finished")
        self.assertEqual(self.worker.requests[0].access_mode, WorkerAccessMode.EDIT)

    def test_execute_waits_for_approval_then_reports_blocked_result(self) -> None:
        self.worker.status = WorkerStatus.BLOCKED
        response = self.handler.respond(
            f"/worker codex execute {self.repo} run workflow",
            f"/worker codex execute {self.repo} run workflow".lower(),
        )
        self.assertEqual(response.caption, "Worker approval")
        approval_id = next(iter(self.handler.pending_approvals))
        approved = self.handler.respond_to_approval(
            f"/approve {approval_id}",
            f"/approve {approval_id}",
        )
        self.assertEqual(approved.caption, "Worker blocked")

    def test_failed_worker_is_never_claimed_as_complete(self) -> None:
        self.worker.status = WorkerStatus.FAILED
        response = self.handler.respond(
            f"/worker codex inspect {self.repo} fail",
            f"/worker codex inspect {self.repo} fail".lower(),
        )
        self.assertEqual(response.caption, "Worker failed")
        self.assertIn("did not complete", response.speech)
        self.assertIn("failure evidence", response.content)

    def test_status_reports_empty_root_configuration_fail_closed(self) -> None:
        empty_config = config(self.root)
        empty_config = WorkerConfig(
            **{**empty_config.__dict__, "allowed_roots": ()}
        )
        handler = WorkerCommandHandler(empty_config, self.registry)
        response = handler.respond("/workers", "/workers")
        self.assertIn("fail closed", response.content)

    def test_repository_redacts_result_evidence_defensively(self) -> None:
        now = datetime.now(UTC)
        record = self.repository.create_run(
            user_id="user-1",
            request=WorkerRequest(
                task="inspect",
                working_directory=self.repo,
                access_mode=WorkerAccessMode.INSPECT,
                timeout_seconds=30,
                requested_worker="codex",
            ),
            result=WorkerResult(
                worker="codex",
                status=WorkerStatus.FAILED,
                summary="API_KEY=summary-secret",
                stdout="Authorization: Bearer stdout-secret",
                stderr="password=stderr-secret",
                exit_code=1,
                files_changed=(),
                command_display=("codex", "api_key=command-secret"),
                started_at=now,
                finished_at=now,
            ),
        )
        serialized = "\n".join(
            (
                record.summary,
                record.stdout,
                record.stderr,
                " ".join(record.command_display),
            )
        )
        self.assertIn("[REDACTED]", serialized)
        for secret in (
            "summary-secret",
            "stdout-secret",
            "stderr-secret",
            "command-secret",
        ):
            self.assertNotIn(secret, serialized)


if __name__ == "__main__":
    unittest.main()
