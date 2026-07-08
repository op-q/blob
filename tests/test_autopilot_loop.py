import sqlite3
import tempfile
import unittest
from pathlib import Path

from server.assistant_api.runtime import AssistantRuntime
from server.assistant_api.session import TerminalMessage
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


if __name__ == "__main__":
    unittest.main()
