import os
import sqlite3
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from server.assistant_api.runtime import AssistantRuntime
from server.assistant_api.app import create_app
from server.assistant_api.session import TerminalMessage
from server.autopilot import AutopilotExecutor, AutopilotReview, CycleResult
from server.storage import (
    AutopilotActivityRepository,
    AutopilotPermissionRepository,
    TaskRepository,
    UserRecord,
    UserRepository,
    initialize_database,
)


class AutopilotLoopTests(unittest.TestCase):
    def make_runtime(
        self,
        repo_root: Path,
    ) -> tuple[AssistantRuntime, AutopilotActivityRepository]:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)
        UserRepository(connection).upsert(UserRecord(id="owner-1", display_name="O"))
        activity_repository = AutopilotActivityRepository(connection)
        runtime = AssistantRuntime(
            task_repository=TaskRepository(connection),
            task_user_id="owner-1",
            autopilot_activity_repository=activity_repository,
            autopilot_activity_user_id="owner-1",
            autopilot_permission_repository=AutopilotPermissionRepository(connection),
            autopilot_permission_user_id="owner-1",
            autopilot_repo_root=str(repo_root),
        )
        return runtime, activity_repository

    def write_backlog_repo(self, root: Path, checklist: str) -> None:
        (root / "docs/product").mkdir(parents=True)
        (root / "docs/saves").mkdir(parents=True)
        (root / "docs/checklist.md").write_text(checklist)
        (root / "docs/product/roadmap.md").write_text("## Current Focus\n")
        (root / "docs/saves/current-handoff.md").write_text("## Recent Message Log\n")

    def test_start_phrase_chooses_task_creates_packet_and_loop_state(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog_repo(
                root,
                """
## Current Sprint

- [ ] Deploy to Fly.io **(owner)**.
- [ ] Render server-owned content in mobile.
""",
            )
            runtime, repository = self.make_runtime(root)

            response = runtime.respond(
                TerminalMessage(text="keep improving yourself while I'm away")
            )

            self.assertTrue(runtime.autopilot_loop.active)
            self.assertEqual(
                runtime.autopilot_loop.task,
                "Render server-owned content in mobile",
            )
            self.assertIn("Autopilot is started", response.speech)
            assert response.content is not None
            self.assertIn("Agent target: Codex", response.content)
            self.assertIn("Objective:", response.content)
            self.assertIn("Render server-owned content", response.content)
            records = repository.list_for_user("owner-1")
            self.assertEqual(records[0].task, "Render server-owned content in mobile")
            self.assertIn("Unchecked checklist item", records[0].reason)

    def test_stop_phrase_pauses_active_loop(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog_repo(
                root, "## Current Sprint\n\n- [ ] Render server-owned content.\n"
            )
            runtime, _ = self.make_runtime(root)
            runtime.respond(
                TerminalMessage(text="keep improving yourself while I'm away")
            )

            response = runtime.respond(TerminalMessage(text="stop"))

            self.assertFalse(runtime.autopilot_loop.active)
            self.assertIn("Autopilot is stopped", response.speech)

    def test_packet_loop_restores_prior_task_status_on_stop(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog_repo(
                root, "## Current Sprint\n\n- [ ] Render server-owned content.\n"
            )
            for prior_status in ("active", "paused", "blocked"):
                with self.subTest(prior_status=prior_status):
                    runtime, _ = self.make_runtime(root)
                    assert runtime.task_repository is not None
                    prior = runtime.task_repository.create_current(
                        user_id="owner-1",
                        objective=f"User task in {prior_status}",
                    )
                    if prior_status != "active":
                        runtime.task_repository.update_current(
                            user_id="owner-1",
                            status=prior_status,
                            blocker="Waiting." if prior_status == "blocked" else "",
                        )

                    started = runtime.respond(
                        TerminalMessage(text="keep improving yourself while I'm away")
                    )
                    self.assertIn("kept safe", started.speech)
                    runtime.respond(TerminalMessage(text="stop"))
                    current = runtime.task_repository.get_current("owner-1")
                    self.assertEqual(current.id, prior.id)
                    self.assertEqual(current.status, prior_status)
                    current_response = runtime.respond(
                        TerminalMessage(text="what is my current task?")
                    )
                    self.assertIn(f"User task in {prior_status}", current_response.content)

    def test_packet_loop_without_prior_task_restores_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog_repo(
                root, "## Current Sprint\n\n- [ ] Render server-owned content.\n"
            )
            runtime, _ = self.make_runtime(root)

            runtime.respond(
                TerminalMessage(text="keep improving yourself while I'm away")
            )
            autopilot_task_id = runtime.autopilot_loop.task_id
            runtime.respond(TerminalMessage(text="stop"))

            assert runtime.task_repository is not None
            self.assertEqual(runtime.autopilot_loop.preserved_task_id, "")
            self.assertEqual(
                runtime.task_repository.get_current("owner-1").id,
                autopilot_task_id,
            )

    def test_start_refuses_protected_backlog_task(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog_repo(
                root, "## Current Sprint\n\n- [ ] Update AGENTS.md.\n"
            )
            runtime, repository = self.make_runtime(root)

            response = runtime.respond(
                TerminalMessage(text="keep improving yourself while I'm away")
            )

            self.assertFalse(runtime.autopilot_loop.active)
            self.assertIn("could not find a safe autopilot task", response.speech)
            self.assertEqual(repository.list_for_user("owner-1"), [])

    def test_start_refuses_push_without_standing_permission(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog_repo(
                root, "## Current Sprint\n\n- [ ] Render server-owned content.\n"
            )
            runtime, repository = self.make_runtime(root)

            response = runtime.respond(
                TerminalMessage(
                    text="keep improving yourself while I'm away and push when done"
                )
            )

            self.assertFalse(runtime.autopilot_loop.active)
            self.assertIn("without your explicit standing grant", response.speech)
            self.assertEqual(repository.list_for_user("owner-1"), [])

    def test_standing_permission_allows_grantable_backlog_task(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog_repo(
                root, "## Current Sprint\n\n- [ ] Push the local dev commit.\n"
            )
            runtime, repository = self.make_runtime(root)
            assert runtime.autopilot_permission_repository is not None
            runtime.autopilot_permission_repository.grant(
                user_id="owner-1",
                action="push",
            )

            response = runtime.respond(
                TerminalMessage(text="keep improving yourself while I'm away")
            )

            self.assertTrue(runtime.autopilot_loop.active)
            self.assertIn("Autopilot is started", response.speech)
            self.assertEqual(
                repository.list_for_user("owner-1")[0].task,
                "Push the local dev commit",
            )

    def test_away_summary_reads_persistent_activity_log(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog_repo(
                root, "## Current Sprint\n\n- [ ] Render server-owned content.\n"
            )
            runtime, repository = self.make_runtime(root)
            runtime.respond(
                TerminalMessage(text="keep improving yourself while I'm away")
            )

            summary_runtime = AssistantRuntime(
                autopilot_activity_repository=repository,
                autopilot_activity_user_id="owner-1",
            )
            summary = summary_runtime.respond(
                TerminalMessage(text="what happened while I was away?")
            )

            self.assertIn("durable autopilot log", summary.speech)
            assert summary.content is not None
            self.assertIn("Autopilot activity", summary.content)
            self.assertIn("Render server-owned content", summary.content)

    def test_start_without_activity_storage_is_truthful(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(
            TerminalMessage(text="keep improving yourself while I'm away")
        )

        self.assertFalse(runtime.autopilot_loop.active)
        self.assertIn("storage", response.speech)
        self.assertIn("before I can keep working", response.speech)

    def test_bare_stop_only_intercepts_while_loop_is_active(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog_repo(
                root, "## Current Sprint\n\n- [ ] Render server-owned content.\n"
            )
            runtime, _ = self.make_runtime(root)

            self.assertIsNone(
                runtime.respond_to_autopilot_conversation("stop", "stop")
            )

            runtime.respond(
                TerminalMessage(text="keep improving yourself while I'm away")
            )
            response = runtime.respond_to_autopilot_conversation("stop", "stop")

            assert response is not None
            self.assertIn("Autopilot is stopped", response.speech)

    def test_away_summary_with_no_activity_is_truthful(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog_repo(
                root, "## Current Sprint\n\n- [ ] Render server-owned content.\n"
            )
            runtime, _ = self.make_runtime(root)

            summary = runtime.respond(
                TerminalMessage(text="what happened while I was away?")
            )

            assert summary.content is not None
            self.assertIn("No autopilot activity logged yet", summary.content)


class FakeCycleExecutor:
    """Stands in for AutopilotExecutor with scripted, per-call outcomes."""

    def __init__(self, statuses: list[str]) -> None:
        self.statuses = list(statuses)
        self.calls: list[dict[str, str]] = []
        # Optional hook run *inside* a cycle to simulate a concurrent "stop"
        # landing while a delegate is in flight.
        self.during_cycle = None

    def run_cycle(
        self,
        *,
        task: str,
        reason: str,
        packet: str,
        next_planned_task: str = "",
    ) -> CycleResult:
        index = len(self.calls)
        self.calls.append({"task": task, "next_planned_task": next_planned_task})
        if self.during_cycle is not None:
            self.during_cycle(index)
        status = self.statuses[index] if index < len(self.statuses) else self.statuses[-1]
        if status == "committed":
            return CycleResult(
                status="committed",
                task=task,
                reason=reason,
                files_changed=["docs/product/x.md"],
                checks_run="check: passed",
                review_result="review approved",
                commit_hash=f"commit{index}",
                detail="task completed and committed",
                next_planned_task=next_planned_task,
            )
        return CycleResult(
            status="failed",
            task=task,
            reason=reason,
            files_changed=["docs/product/x.md"],
            checks_run="check: failed (exit 1)",
            detail="validation failed, all changes reverted: FAILED (errors=1)",
            next_planned_task=next_planned_task,
        )


class GatedCycleExecutor(FakeCycleExecutor):
    def __init__(self, statuses: list[str]) -> None:
        super().__init__(statuses)
        self.started = threading.Event()
        self.release = threading.Event()

    def run_cycle(
        self,
        *,
        task: str,
        reason: str,
        packet: str,
        next_planned_task: str = "",
    ) -> CycleResult:
        self.started.set()
        if not self.release.wait(timeout=2):
            raise AssertionError("Test did not release the gated cycle.")
        return super().run_cycle(
            task=task,
            reason=reason,
            packet=packet,
            next_planned_task=next_planned_task,
        )


class ExplodingCycleExecutor:
    def run_cycle(self, **_kwargs) -> CycleResult:  # type: ignore[no-untyped-def]
        raise RuntimeError("delegate boundary exploded")


def git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout


class RecordingReviewer:
    def __init__(self, verdict: AutopilotReview) -> None:
        self.verdict = verdict
        self.calls: list[dict[str, str]] = []

    def review(self, *, task: str, packet: str, staged_diff: str) -> AutopilotReview:
        self.calls.append(
            {"task": task, "packet": packet, "staged_diff": staged_diff}
        )
        return self.verdict


class AutopilotCycleTests(unittest.TestCase):
    def make_runtime(
        self,
        repo_root: Path,
        *,
        executor: object | None = None,
    ) -> tuple[AssistantRuntime, AutopilotActivityRepository]:
        connection = sqlite3.connect(":memory:", check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)
        UserRepository(connection).upsert(UserRecord(id="owner-1", display_name="O"))
        activity_repository = AutopilotActivityRepository(connection)
        runtime = AssistantRuntime(
            task_repository=TaskRepository(connection),
            task_user_id="owner-1",
            autopilot_activity_repository=activity_repository,
            autopilot_activity_user_id="owner-1",
            autopilot_permission_repository=AutopilotPermissionRepository(connection),
            autopilot_permission_user_id="owner-1",
            autopilot_repo_root=str(repo_root),
            autopilot_executor=executor,
        )
        return runtime, activity_repository

    def write_backlog(self, root: Path, checklist: str) -> None:
        (root / "docs/product").mkdir(parents=True, exist_ok=True)
        (root / "docs/saves").mkdir(parents=True, exist_ok=True)
        (root / "docs/checklist.md").write_text(checklist)
        (root / "docs/product/roadmap.md").write_text("## Current Focus\n")
        (root / "docs/saves/current-handoff.md").write_text("## Recent Message Log\n")

    TWO_TASKS = (
        "## Current Sprint\n\n"
        "- [ ] Render server-owned content in mobile.\n"
        "- [ ] Add compact task and routine records.\n"
    )

    def start(self, runtime: AssistantRuntime):
        return runtime.respond(
            TerminalMessage(text="keep improving yourself while I'm away")
        )

    def test_one_cycle_next_planned_is_the_next_backlog_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog(root, self.TWO_TASKS)
            executor = FakeCycleExecutor(["committed"])
            runtime, repository = self.make_runtime(root, executor=executor)

            # Default budget is one cycle.
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("BLOB_AUTOPILOT_MAX_CYCLES", None)
                response = self.start(runtime)

            self.assertEqual(len(executor.calls), 1)
            self.assertFalse(runtime.autopilot_loop.active)
            rows = repository.list_for_user("owner-1")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].task, "Render server-owned content in mobile")
            self.assertEqual(
                rows[0].next_planned_task, "Add compact task and routine records"
            )
            self.assertEqual(rows[0].commit_hash, "commit0")
            self.assertIn("committed", response.speech)

    def test_loop_runs_successive_cycles_until_backlog_exhausted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog(root, self.TWO_TASKS)
            executor = FakeCycleExecutor(["committed", "committed"])
            runtime, repository = self.make_runtime(root, executor=executor)

            with patch.dict(os.environ, {"BLOB_AUTOPILOT_MAX_CYCLES": "5"}):
                self.start(runtime)

            self.assertEqual(len(executor.calls), 2)
            self.assertEqual(
                [call["task"] for call in executor.calls],
                [
                    "Render server-owned content in mobile",
                    "Add compact task and routine records",
                ],
            )
            self.assertFalse(runtime.autopilot_loop.active)
            rows = repository.list_for_user("owner-1")
            self.assertEqual(len(rows), 2)
            # Newest first: the last cycle exhausted the backlog.
            self.assertEqual(rows[0].task, "Add compact task and routine records")
            self.assertEqual(rows[0].next_planned_task, "")

    def test_failed_cycle_stops_loop_without_thrash_and_is_truthful(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog(root, self.TWO_TASKS)
            executor = FakeCycleExecutor(["failed", "committed"])
            runtime, repository = self.make_runtime(root, executor=executor)

            with patch.dict(os.environ, {"BLOB_AUTOPILOT_MAX_CYCLES": "5"}):
                response = self.start(runtime)

            # One failing cycle, then nothing: no thrash into the next task.
            self.assertEqual(len(executor.calls), 1)
            self.assertFalse(runtime.autopilot_loop.active)
            rows = repository.list_for_user("owner-1")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].commit_hash, "")
            self.assertIn("failed", rows[0].review_result)
            self.assertIn("reverted", rows[0].review_result)
            self.assertIn("could not finish", response.speech)

    def test_failed_cycle_restores_the_prior_blocked_task(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog(root, self.TWO_TASKS)
            executor = FakeCycleExecutor(["failed"])
            runtime, _ = self.make_runtime(root, executor=executor)
            assert runtime.task_repository is not None
            prior = runtime.task_repository.create_current(
                user_id="owner-1",
                objective="User task before autopilot",
            )
            runtime.task_repository.update_current(
                user_id="owner-1",
                status="blocked",
                blocker="Waiting on a decision.",
            )

            response = self.start(runtime)

            current = runtime.task_repository.get_current("owner-1")
            self.assertEqual(current.id, prior.id)
            self.assertEqual(current.status, "blocked")
            self.assertIn("stayed safe", response.speech)

    def test_stop_during_a_running_cycle_halts_before_the_next(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog(root, self.TWO_TASKS)
            executor = FakeCycleExecutor(["committed", "committed"])
            runtime, repository = self.make_runtime(root, executor=executor)

            def stop_mid_flight(index: int) -> None:
                if index == 0:
                    runtime.autopilot_loop.active = False

            executor.during_cycle = stop_mid_flight

            with patch.dict(os.environ, {"BLOB_AUTOPILOT_MAX_CYCLES": "5"}):
                self.start(runtime)

            # The in-flight cycle finished and logged; nothing new dispatched.
            self.assertEqual(len(executor.calls), 1)
            self.assertFalse(runtime.autopilot_loop.active)
            rows = repository.list_for_user("owner-1")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].commit_hash, "commit0")

    def test_background_stop_mid_cycle_prevents_the_next_dispatch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog(root, self.TWO_TASKS)
            executor = GatedCycleExecutor(["committed", "committed"])
            runtime, _ = self.make_runtime(root, executor=executor)
            assert runtime.task_repository is not None
            prior = runtime.task_repository.create_current(
                user_id="owner-1",
                objective="User task before background autopilot",
            )
            application = create_app(runtime=runtime)

            with patch.dict(os.environ, {"BLOB_AUTOPILOT_MAX_CYCLES": "5"}):
                started = self.start(runtime)
                self.assertEqual(started.face_state.value, "working")
                self.assertIn("Work run:", started.content)
                self.assertTrue(executor.started.wait(timeout=2))
                stopped = runtime.respond(TerminalMessage(text="stop"))
                self.assertIn("in-flight cycle will finish", stopped.speech)
                executor.release.set()
                run_id = started.content.rsplit(" ", 1)[-1]
                final = application.work_runs.wait(run_id, timeout=2)

            self.assertIsNotNone(final)
            self.assertEqual(final.status, "succeeded")
            self.assertEqual(len(executor.calls), 1)
            self.assertFalse(runtime.autopilot_loop.active)
            current = runtime.task_repository.get_current("owner-1")
            self.assertEqual(current.id, prior.id)
            progress = [
                event.message for event in final.events if event.type == "progress"
            ]
            self.assertEqual(len([line for line in progress if line.startswith("cycle started:")]), 1)
            self.assertEqual(len([line for line in progress if line.startswith("cycle committed")]), 1)

    def test_failed_background_cycle_marks_the_work_run_failed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog(root, self.TWO_TASKS)
            runtime, _ = self.make_runtime(
                root,
                executor=FakeCycleExecutor(["failed"]),
            )
            application = create_app(runtime=runtime)

            started = self.start(runtime)
            run_id = started.content.rsplit(" ", 1)[-1]
            final = application.work_runs.wait(run_id, timeout=2)

            self.assertIsNotNone(final)
            self.assertEqual(final.status, "failed")
            self.assertIn("could not finish", final.error)
            self.assertEqual(
                final.response.response_source,
                "server-autopilot-failed",
            )

    def test_background_cycle_exception_restores_the_prior_task(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog(root, self.TWO_TASKS)
            runtime, _ = self.make_runtime(root, executor=ExplodingCycleExecutor())
            assert runtime.task_repository is not None
            prior = runtime.task_repository.create_current(
                user_id="owner-1",
                objective="Task before an exploding delegate",
            )
            application = create_app(runtime=runtime)

            started = self.start(runtime)
            run_id = started.content.rsplit(" ", 1)[-1]
            final = application.work_runs.wait(run_id, timeout=2)

            self.assertIsNotNone(final)
            self.assertEqual(final.status, "failed")
            self.assertIn("delegate boundary exploded", final.error)
            current = runtime.task_repository.get_current("owner-1")
            self.assertEqual(current.id, prior.id)
            self.assertFalse(runtime.autopilot_loop.active)

    def test_background_dispatch_failure_restores_the_prior_task(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_backlog(root, self.TWO_TASKS)
            runtime, _ = self.make_runtime(
                root,
                executor=FakeCycleExecutor(["committed"]),
            )
            assert runtime.task_repository is not None
            prior = runtime.task_repository.create_current(
                user_id="owner-1",
                objective="Task before dispatch failure",
            )

            def fail_dispatch(*_args, **_kwargs):  # type: ignore[no-untyped-def]
                raise RuntimeError("work manager unavailable")

            runtime.background_dispatch = fail_dispatch

            response = self.start(runtime)

            self.assertEqual(response.face_state.value, "error")
            self.assertIn("restored your task capsule", response.speech)
            current = runtime.task_repository.get_current("owner-1")
            self.assertEqual(current.id, prior.id)
            self.assertFalse(runtime.autopilot_loop.active)

    def test_real_executor_runs_in_background_with_progress(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "repo"
            repo.mkdir()
            git(repo, "init", "--initial-branch=dev")
            git(repo, "config", "user.email", "t@example.com")
            git(repo, "config", "user.name", "Test")
            self.write_backlog(
                repo,
                "## Current Sprint\n\n- [ ] Render server-owned content in mobile.\n",
            )
            git(repo, "add", "-A")
            git(repo, "commit", "-m", "seed")
            delegate = (
                "import pathlib; "
                "pathlib.Path('docs/product/generated.md').write_text('done\\n')"
            )
            executor = AutopilotExecutor(
                repo,
                delegate_command=("python3", "-c", delegate),
                check_command=("python3", "-c", "raise SystemExit(0)"),
                reviewer=RecordingReviewer(AutopilotReview.approve()),
                review_mode="required",
            )
            runtime, _ = self.make_runtime(repo, executor=executor)
            application = create_app(runtime=runtime)

            started = self.start(runtime)
            self.assertEqual(started.face_state.value, "working")
            self.assertIn("Task: Render server-owned content", started.content)
            run_id = started.content.rsplit(" ", 1)[-1]
            final = application.work_runs.wait(run_id, timeout=3)

            self.assertIsNotNone(final)
            self.assertEqual(final.status, "succeeded")
            self.assertEqual(final.response.response_source, "server-autopilot-summary")
            progress = [
                event.message for event in final.events if event.type == "progress"
            ]
            self.assertTrue(progress[0].startswith("cycle started:"))
            self.assertTrue(progress[-1].startswith("cycle committed"))
            self.assertTrue((repo / "docs/product/generated.md").exists())
            self.assertEqual(git(repo, "status", "--porcelain"), "")

    def test_real_executor_runs_one_full_cycle_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "repo"
            repo.mkdir()
            git(repo, "init", "--initial-branch=dev")
            git(repo, "config", "user.email", "t@example.com")
            git(repo, "config", "user.name", "Test")
            self.write_backlog(
                repo,
                "## Current Sprint\n\n- [ ] Render server-owned content in mobile.\n",
            )
            git(repo, "add", "-A")
            git(repo, "commit", "-m", "seed")

            delegate = (
                "import pathlib; "
                "pathlib.Path('docs/product/generated.md').write_text('done\\n')"
            )
            reviewer = RecordingReviewer(AutopilotReview.approve())
            executor = AutopilotExecutor(
                repo,
                delegate_command=("python3", "-c", delegate),
                check_command=("python3", "-c", "raise SystemExit(0)"),
                reviewer=reviewer,
                review_mode="required",
            )
            runtime, repository = self.make_runtime(repo, executor=executor)

            response = self.start(runtime)

            self.assertFalse(runtime.autopilot_loop.active)
            rows = repository.list_for_user("owner-1")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].task, "Render server-owned content in mobile")
            self.assertEqual(rows[0].files_changed, "docs/product/generated.md")
            self.assertEqual(
                rows[0].checks_run, " ".join(executor.check_command) + ": passed"
            )
            self.assertEqual(rows[0].review_result, "review approved")
            self.assertTrue(rows[0].commit_hash)
            self.assertEqual(len(reviewer.calls), 1)
            self.assertIn("generated.md", reviewer.calls[0]["staged_diff"])
            self.assertIn("committed", response.speech)
            self.assertIn(
                "Autopilot:", git(repo, "log", "-1", "--format=%s")
            )
            self.assertEqual(git(repo, "status", "--porcelain"), "")

    def test_rejected_review_reverts_and_preserves_reasons_in_activity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "repo"
            repo.mkdir()
            git(repo, "init", "--initial-branch=dev")
            git(repo, "config", "user.email", "t@example.com")
            git(repo, "config", "user.name", "Test")
            self.write_backlog(
                repo,
                "## Current Sprint\n\n- [ ] Tighten the autopilot gate.\n",
            )
            git(repo, "add", "-A")
            git(repo, "commit", "-m", "seed")

            delegate = (
                "import pathlib; "
                "pathlib.Path('docs/product/generated.md').write_text('unsafe\\n')"
            )
            reviewer = RecordingReviewer(
                AutopilotReview.reject("unsafe authorization boundary")
            )
            executor = AutopilotExecutor(
                repo,
                delegate_command=("python3", "-c", delegate),
                check_command=("python3", "-c", "raise SystemExit(0)"),
                reviewer=reviewer,
                review_mode="required",
            )
            runtime, repository = self.make_runtime(repo, executor=executor)

            response = self.start(runtime)

            self.assertFalse(runtime.autopilot_loop.active)
            rows = repository.list_for_user("owner-1")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].commit_hash, "")
            self.assertIn(
                "review rejected: unsafe authorization boundary",
                rows[0].review_result,
            )
            self.assertIn("failed", rows[0].review_result)
            self.assertIn("reverted", rows[0].review_result)
            self.assertEqual(len(reviewer.calls), 1)
            self.assertFalse((repo / "docs/product/generated.md").exists())
            self.assertEqual(git(repo, "status", "--porcelain"), "")
            self.assertEqual(git(repo, "log", "-1", "--format=%s").strip(), "seed")
            self.assertIn("could not finish", response.speech)


class AutopilotOwnerScopingTests(unittest.TestCase):
    def make_runtime(self, repo_root: Path):
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)
        UserRepository(connection).upsert(UserRecord(id="owner-1", display_name="O"))
        permission_repository = AutopilotPermissionRepository(connection)
        runtime = AssistantRuntime(
            task_repository=TaskRepository(connection),
            task_user_id="owner-1",
            autopilot_activity_repository=AutopilotActivityRepository(connection),
            autopilot_activity_user_id="owner-1",
            autopilot_permission_repository=permission_repository,
            autopilot_permission_user_id="owner-1",
            autopilot_repo_root=str(repo_root),
        )
        return runtime, permission_repository

    def backlog(self, root: Path) -> None:
        (root / "docs/product").mkdir(parents=True, exist_ok=True)
        (root / "docs/saves").mkdir(parents=True, exist_ok=True)
        (root / "docs/checklist.md").write_text(
            "## Current Sprint\n\n- [ ] Render server-owned content.\n"
        )
        (root / "docs/product/roadmap.md").write_text("## Current Focus\n")
        (root / "docs/saves/current-handoff.md").write_text("## Recent Message Log\n")

    def test_non_owner_start_is_refused_and_loop_not_started(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.backlog(root)
            runtime, _ = self.make_runtime(root)
            with patch.dict(
                os.environ, {"BLOB_AUTOPILOT_OWNER_USER_ID": "someone-else"}
            ):
                response = runtime.respond(
                    TerminalMessage(text="keep improving yourself while I'm away")
                )
            self.assertFalse(runtime.autopilot_loop.active)
            self.assertIn("owner", response.speech.lower())

    def test_configured_owner_can_start(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.backlog(root)
            runtime, _ = self.make_runtime(root)
            with patch.dict(os.environ, {"BLOB_AUTOPILOT_OWNER_USER_ID": "owner-1"}):
                response = runtime.respond(
                    TerminalMessage(text="keep improving yourself while I'm away")
                )
            self.assertTrue(runtime.autopilot_loop.active)
            self.assertIn("Autopilot is started", response.speech)

    def test_conversational_grant_confirms_then_records(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.backlog(root)
            runtime, repository = self.make_runtime(root)
            with patch.dict(os.environ, {"BLOB_AUTOPILOT_OWNER_USER_ID": "owner-1"}):
                ask = runtime.respond(TerminalMessage(text="you may push on your own"))
                self.assertIn("Confirm", ask.caption)
                self.assertFalse(
                    repository.is_allowed(user_id="owner-1", action="push")
                )
                done = runtime.respond(TerminalMessage(text="yes"))
            self.assertIn("recorded: push", done.speech)
            self.assertTrue(repository.is_allowed(user_id="owner-1", action="push"))

    def test_conversational_grant_declined_records_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.backlog(root)
            runtime, repository = self.make_runtime(root)
            with patch.dict(os.environ, {"BLOB_AUTOPILOT_OWNER_USER_ID": "owner-1"}):
                runtime.respond(TerminalMessage(text="you may push"))
                declined = runtime.respond(TerminalMessage(text="no"))
            self.assertIn("did not record", declined.speech)
            self.assertFalse(repository.is_allowed(user_id="owner-1", action="push"))

    def test_conversational_grant_refused_for_non_owner(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.backlog(root)
            runtime, repository = self.make_runtime(root)
            # No owner configured → nobody is the owner → grant is refused.
            response = runtime.respond(TerminalMessage(text="you may push"))
            self.assertIn("owner", response.speech.lower())
            self.assertFalse(repository.is_allowed(user_id="owner-1", action="push"))

    def test_conversational_revoke_removes_grant(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.backlog(root)
            runtime, repository = self.make_runtime(root)
            repository.grant(user_id="owner-1", action="push")
            with patch.dict(os.environ, {"BLOB_AUTOPILOT_OWNER_USER_ID": "owner-1"}):
                response = runtime.respond(TerminalMessage(text="revoke push"))
            self.assertIn("revoked: push", response.speech)
            self.assertFalse(repository.is_allowed(user_id="owner-1", action="push"))

    def test_grants_list_shows_active_grants(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.backlog(root)
            runtime, repository = self.make_runtime(root)
            repository.grant(user_id="owner-1", action="push")
            with patch.dict(os.environ, {"BLOB_AUTOPILOT_OWNER_USER_ID": "owner-1"}):
                response = runtime.respond(
                    TerminalMessage(text="what can autopilot do on its own?")
                )
            assert response.content is not None
            self.assertIn("push", response.content)


if __name__ == "__main__":
    unittest.main()
