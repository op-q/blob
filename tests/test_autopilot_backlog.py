import sqlite3
import unittest
from pathlib import Path

from server.autopilot.backlog import (
    choose_backlog_task,
    ranked_backlog_candidates,
)
from server.storage import (
    AutopilotActivityRepository,
    UserRecord,
    UserRepository,
    initialize_database,
)


class AutopilotBacklogTests(unittest.TestCase):
    def test_fixture_checklist_produces_ranked_candidates_and_records_reason(self) -> None:
        checklist = """
## Current Sprint

- [ ] Deploy to Fly.io **(owner: fly auth)**.
- [ ] Persistent activity log.
- [ ] Task chooser + delegation packet from backlog docs.
"""
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        repository = AutopilotActivityRepository(connection)

        candidates = ranked_backlog_candidates(checklist_text=checklist)
        chosen = choose_backlog_task(
            checklist_text=checklist,
            activity_repository=repository,
            user_id="user-1",
        )

        self.assertEqual(len(candidates), 3)
        self.assertTrue(candidates[0].owner_gated)
        assert chosen is not None
        self.assertEqual(chosen.task, "Persistent activity log")
        records = repository.list_for_user("user-1")
        self.assertEqual(records[0].task, "Persistent activity log")
        self.assertIn("Unchecked checklist item", records[0].reason)
        connection.close()

    def test_owner_gated_push_or_deploy_tasks_are_skipped(self) -> None:
        checklist = """
## Current Sprint

- [ ] Push migrations to hosted Supabase **(owner)**.
- [ ] Deploy to Fly.io **(owner)**.
- [ ] Render server-owned face state.
"""

        chosen = choose_backlog_task(checklist_text=checklist)

        assert chosen is not None
        self.assertEqual(chosen.task, "Render server-owned face state")

    def test_real_repo_checklist_produces_non_empty_ranked_list(self) -> None:
        checklist = Path("docs/checklist.md").read_text()

        candidates = ranked_backlog_candidates(checklist_text=checklist)

        self.assertTrue(candidates)
        self.assertTrue(candidates[0].task)


if __name__ == "__main__":
    unittest.main()
