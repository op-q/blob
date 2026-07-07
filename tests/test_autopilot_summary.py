from __future__ import annotations

import unittest

from server.autopilot.summary import format_away_summary
from server.storage.repositories import AutopilotActivityRecord


def make_record(
    *,
    id: str = "record-1",
    user_id: str = "user-1",
    task: str = "Do the work.",
    reason: str = "",
    files_changed: str = "",
    checks_run: str = "",
    review_result: str = "",
    commit_hash: str = "",
    push_pr_link: str = "",
    next_planned_task: str = "",
) -> AutopilotActivityRecord:
    return AutopilotActivityRecord(
        id=id,
        user_id=user_id,
        task=task,
        reason=reason,
        files_changed=files_changed,
        checks_run=checks_run,
        review_result=review_result,
        commit_hash=commit_hash,
        push_pr_link=push_pr_link,
        next_planned_task=next_planned_task,
    )


class AwaySummaryTests(unittest.TestCase):
    def test_empty_list_exact_string(self) -> None:
        self.assertEqual(
            "No autopilot activity recorded while you were away.",
            format_away_summary([]),
        )

    def test_one_full_record_renders_all_labeled_lines_in_order(self) -> None:
        summary = format_away_summary(
            [
                make_record(
                    task="Build backlog chooser.",
                    reason="It was the first clean backlog item.",
                    files_changed="server/autopilot/backlog.py",
                    checks_run="python -m unittest tests.test_autopilot_backlog",
                    review_result="No issues found.",
                    commit_hash="abc123",
                    push_pr_link="https://example.test/pr/1",
                    next_planned_task="Format away summary.",
                )
            ]
        )

        self.assertEqual(
            "\n".join(
                [
                    "While you were away I worked on 1 task:",
                    "1. Build backlog chooser.",
                    "   why: It was the first clean backlog item.",
                    "   files: server/autopilot/backlog.py",
                    "   checks: python -m unittest tests.test_autopilot_backlog",
                    "   review: No issues found.",
                    "   commit: abc123",
                    "   link: https://example.test/pr/1",
                    "Next planned: Format away summary.",
                ]
            ),
            summary,
        )

    def test_empty_fields_are_omitted(self) -> None:
        summary = format_away_summary(
            [
                make_record(
                    task="Format away summary.",
                    reason="Needed for return briefing.",
                    checks_run="not run",
                )
            ]
        )

        self.assertEqual(
            "\n".join(
                [
                    "While you were away I worked on 1 task:",
                    "1. Format away summary.",
                    "   why: Needed for return briefing.",
                    "   checks: not run",
                ]
            ),
            summary,
        )
        self.assertNotIn("files:", summary)
        self.assertNotIn("review:", summary)
        self.assertNotIn("commit:", summary)
        self.assertNotIn("link:", summary)
        self.assertNotIn("Next planned:", summary)

    def test_newest_first_input_is_rendered_oldest_first(self) -> None:
        newest = make_record(
            id="new",
            task="Second task.",
            next_planned_task="Third task.",
        )
        oldest = make_record(
            id="old",
            task="First task.",
        )

        summary = format_away_summary([newest, oldest])

        self.assertEqual(
            "\n".join(
                [
                    "While you were away I worked on 2 tasks:",
                    "1. First task.",
                    "2. Second task.",
                    "Next planned: Third task.",
                ]
            ),
            summary,
        )

    def test_plural_vs_singular_first_line(self) -> None:
        singular = format_away_summary([make_record(task="Only task.")])
        plural = format_away_summary(
            [
                make_record(id="new", task="New task."),
                make_record(id="old", task="Old task."),
            ]
        )

        self.assertTrue(singular.startswith("While you were away I worked on 1 task:"))
        self.assertTrue(plural.startswith("While you were away I worked on 2 tasks:"))

    def test_next_planned_comes_from_newest_record_and_is_omitted_when_empty(self) -> None:
        summary = format_away_summary(
            [
                make_record(id="new", task="Newest task.", next_planned_task="Use newest next."),
                make_record(id="old", task="Oldest task.", next_planned_task="Ignore older next."),
            ]
        )
        no_next = format_away_summary(
            [
                make_record(id="new", task="Newest task.", next_planned_task=""),
                make_record(id="old", task="Oldest task.", next_planned_task="Ignore older next."),
            ]
        )

        self.assertIn("Next planned: Use newest next.", summary)
        self.assertNotIn("Ignore older next.", summary)
        self.assertNotIn("Next planned:", no_next)


if __name__ == "__main__":
    unittest.main()
