import sqlite3
import unittest
from pathlib import Path

from server.autopilot.backlog import (
    candidates_from_save_file,
    choose_backlog_task,
    ranked_backlog_candidates,
)
from server.storage import (
    AutopilotActivityRepository,
    UserRecord,
    UserRepository,
    initialize_database,
)


SECTIONED_CHECKLIST = """
# Blob Checklist

## Milestone 1 - Server Owned Loop

- [ ] Add activity log repository.
- [x] Already finished milestone task.

## Milestone 2 - Client Polish

- [ ] Render away summary in the client.
      This continuation should be joined.

## Current Sprint: Next-Week MVP Demo (target ~2026-07-09)

1. Autopilot foundation
   - [x] Wire the completed shell.
   - [ ] Build backlog chooser
         that reads planning docs
         and picks a small next step.
   - [ ] **(owner: DNS + cert)** Configure hosted install script.
   - [ ] Mention AGENTS.md in a protected item.
   - [ ] Prepare supabase/migrations/0001_initial_schema.sql alignment notes.
   - [ ] Touch server/assistant_api/foo.py safely.

## Standing Hygiene

- [ ] This hygiene item should be ignored.

## Notes

- [ ] Ignored unchecked box outside target sections.
"""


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
        self.assertIn("Skipped 1", records[0].reason)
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

    def test_sprint_items_rank_first_even_with_suffixed_heading(self) -> None:
        # Regression (Fable patch intent): the sprint section sits AFTER the
        # milestones in the fixture and its heading carries a suffix; sprint
        # items must still rank first.
        candidates = ranked_backlog_candidates(checklist_text=SECTIONED_CHECKLIST)

        self.assertEqual(
            candidates[0].task,
            "Build backlog chooser that reads planning docs and picks a small "
            "next step",
        )
        self.assertIn("Current Sprint", candidates[0].reason)
        milestone_ranks = [
            index
            for index, candidate in enumerate(candidates)
            if "Milestone" in candidate.reason
        ]
        sprint_ranks = [
            index
            for index, candidate in enumerate(candidates)
            if "Current Sprint" in candidate.reason
        ]
        self.assertTrue(max(sprint_ranks) < min(milestone_ranks))

    def test_multi_line_items_are_joined_and_non_target_sections_ignored(self) -> None:
        candidates = ranked_backlog_candidates(checklist_text=SECTIONED_CHECKLIST)
        tasks = [candidate.task for candidate in candidates]

        self.assertIn(
            "Render away summary in the client. This continuation should be joined",
            tasks,
        )
        self.assertNotIn("Wire the completed shell", tasks)
        self.assertNotIn("Already finished milestone task", tasks)
        self.assertNotIn("This hygiene item should be ignored", tasks)
        self.assertNotIn("Ignored unchecked box outside target sections", tasks)

    def test_protected_classification_uses_guardrails(self) -> None:
        candidates = ranked_backlog_candidates(checklist_text=SECTIONED_CHECKLIST)
        by_task = {candidate.task: candidate for candidate in candidates}

        self.assertTrue(by_task["Mention AGENTS.md in a protected item"].protected)
        self.assertTrue(
            by_task[
                "Prepare supabase/migrations/0001_initial_schema.sql alignment notes"
            ].protected
        )
        self.assertFalse(by_task["Touch server/assistant_api/foo.py safely"].protected)

    def test_chooser_skips_protected_leader(self) -> None:
        checklist = """
## Current Sprint

- [ ] Update AGENTS.md wording.
- [ ] Write the away summary formatter.
"""

        chosen = choose_backlog_task(checklist_text=checklist)

        assert chosen is not None
        self.assertEqual(chosen.task, "Write the away summary formatter")

    def test_numbered_save_followups_are_split(self) -> None:
        save_text = (
            "| Date | Work |\n| --- | --- |\n"
            "| 2026-07-06 | FOLLOW-UPS: (1) widen coding intent. (2) approval UX. |\n"
        )

        candidates = candidates_from_save_file(save_text)

        self.assertEqual(
            [candidate.task for candidate in candidates],
            ["widen coding intent.", "approval UX."],
        )
        self.assertEqual(candidates[0].source, "docs/saves/current-handoff.md")

    def test_real_repo_checklist_produces_non_empty_ranked_list(self) -> None:
        checklist = Path("docs/checklist.md").read_text()

        candidates = ranked_backlog_candidates(checklist_text=checklist)

        self.assertTrue(candidates)
        self.assertTrue(candidates[0].task)
        self.assertIn("Current Sprint", candidates[0].reason)


if __name__ == "__main__":
    unittest.main()
