import sqlite3
import unittest
from datetime import UTC, datetime

from server.assistant_api.runtime import AssistantRuntime
from server.assistant_api.schedule_intent import (
    ScheduleParseError,
    is_schedule_cancel_request,
    next_occurrence,
    parse_schedule_draft,
)
from server.assistant_api.session import TerminalMessage
from server.storage import (
    QueuedTaskRepository,
    ScheduledItemRepository,
    UserRecord,
    UserRepository,
    initialize_database,
)


NOW = datetime(2026, 7, 13, 15, 0, tzinfo=UTC)
TIMEZONE = "Europe/Stockholm"


class ScheduleIntentParsingTests(unittest.TestCase):
    def test_parses_one_shot_tomorrow_and_relative_time(self) -> None:
        tomorrow = parse_schedule_draft(
            "remind me to call mom tomorrow at 9",
            now=NOW,
            timezone_name=TIMEZONE,
        )
        relative = parse_schedule_draft(
            "remind me to stretch in 20 minutes",
            now=NOW,
            timezone_name=TIMEZONE,
        )

        self.assertEqual(tomorrow.schedule["kind"], "at")
        self.assertEqual(tomorrow.action_text, "call mom")
        self.assertEqual(tomorrow.next_fire_at, datetime(2026, 7, 14, 7, 0, tzinfo=UTC))
        self.assertEqual(relative.action_text, "stretch")
        self.assertEqual(relative.next_fire_at, datetime(2026, 7, 13, 15, 20, tzinfo=UTC))

    def test_parses_v1_recurrence_vocabulary(self) -> None:
        cases = (
            ("every day at 8, check in", "daily", None),
            ("every weekday at 8:30, give me a brief", "weekdays", None),
            ("every friday at 17:00, wrap the week", "weekly", "friday"),
        )

        for text, kind, weekday in cases:
            with self.subTest(text=text):
                draft = parse_schedule_draft(text, now=NOW, timezone_name=TIMEZONE)
                self.assertEqual(draft.schedule["kind"], kind)
                self.assertEqual(draft.schedule.get("weekday"), weekday)
                self.assertGreater(draft.next_fire_at, NOW)

    def test_no_default_time_and_garbage_are_refused(self) -> None:
        with self.assertRaisesRegex(ScheduleParseError, "do not pick a default"):
            parse_schedule_draft(
                "every morning, give me a brief",
                now=NOW,
                timezone_name=TIMEZONE,
            )
        with self.assertRaisesRegex(ScheduleParseError, "concrete time"):
            parse_schedule_draft(
                "remind me sometime-ish to call mom",
                now=NOW,
                timezone_name=TIMEZONE,
            )

    def test_recurrence_calculation_skips_weekends(self) -> None:
        friday_evening = datetime(2026, 7, 17, 18, 0, tzinfo=UTC)

        occurrence = next_occurrence(
            {"kind": "weekdays", "time": "08:30"},
            TIMEZONE,
            after=friday_evening,
        )

        self.assertEqual(occurrence, datetime(2026, 7, 20, 6, 30, tzinfo=UTC))

    def test_one_shot_capture_still_rejects_dst_gap_time(self) -> None:
        with self.assertRaisesRegex(ScheduleParseError, "clock changes"):
            parse_schedule_draft(
                "remind me to check the oven 2027-03-28 at 2:30",
                now=datetime(2027, 3, 27, 9, 0, tzinfo=UTC),
                timezone_name=TIMEZONE,
            )

    def test_cancel_detection_requires_schedule_noun_or_concrete_time(self) -> None:
        for text in (
            "delete the note about milk",
            "cancel the codex task",
            "stop the current task",
            "remove the github connector",
        ):
            with self.subTest(text=text):
                self.assertFalse(is_schedule_cancel_request(text))

        for text in (
            "cancel the 6pm reminder",
            "cancel my daily reminder",
            "cancel the 18:00 one",
        ):
            with self.subTest(text=text):
                self.assertTrue(is_schedule_cancel_request(text))


class ScheduleConversationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(self.connection)
        UserRepository(self.connection).upsert(UserRecord(id="user-1", display_name="O"))
        self.repository = ScheduledItemRepository(self.connection)
        self.queued_tasks = QueuedTaskRepository(self.connection)
        self.runtime = AssistantRuntime(
            scheduled_item_repository=self.repository,
            schedule_user_id="user-1",
            queued_task_repository=self.queued_tasks,
            queued_task_user_id="user-1",
            schedule_timezone=TIMEZONE,
            schedule_clock=lambda: NOW,
        )

    def tearDown(self) -> None:
        self.connection.close()

    def test_capture_confirms_before_persisting(self) -> None:
        draft = self.runtime.respond(
            TerminalMessage(text="remind me to call mom tomorrow at 9")
        )

        self.assertEqual(draft.caption, "Confirm schedule")
        self.assertIn("Europe/Stockholm", draft.content)
        self.assertEqual(self.repository.list_for_user("user-1"), [])

        saved = self.runtime.respond(TerminalMessage(text="yes"))

        self.assertEqual(saved.caption, "Scheduled")
        self.assertEqual(len(self.repository.list_for_user("user-1")), 1)

    def test_shakeout_remember_phrase_persists_after_confirmation(self) -> None:
        self.runtime.respond(
            TerminalMessage(text="remember my meeting at 2 tomorrow")
        )
        self.runtime.respond(TerminalMessage(text="lock it in"))

        item = self.repository.list_for_user("user-1")[0]
        self.assertEqual(item.action["text"], "my meeting")
        self.assertEqual(item.schedule["kind"], "at")

    def test_confirmed_briefing_schedule_uses_read_only_action_kind(self) -> None:
        self.runtime.respond(
            TerminalMessage(text="every day at 8, give me my briefing")
        )
        self.runtime.respond(TerminalMessage(text="yes"))

        item = self.repository.list_for_user("user-1")[0]
        self.assertEqual(item.action, {"type": "briefing"})

    def test_banked_tasks_ping_uses_confirmed_user_time_and_no_default(self) -> None:
        draft = self.runtime.respond(
            TerminalMessage(text="ping me when my tokens are back around 9")
        )

        self.assertEqual(draft.caption, "Confirm schedule")
        self.assertIn("Banked tasks ping", draft.content)
        self.assertIn("9:00 AM", draft.content)
        self.assertEqual(self.repository.list_for_user("user-1"), [])

        saved = self.runtime.respond(TerminalMessage(text="yes"))
        item = self.repository.list_for_user("user-1")[0]

        self.assertEqual(saved.caption, "Scheduled")
        self.assertEqual(item.action, {"type": "banked_tasks"})
        self.assertEqual(item.spec_text, "ping me when my tokens are back around 9")

        missing_time = self.runtime.respond(
            TerminalMessage(text="ping me when my tokens are back")
        )
        self.assertEqual(missing_time.caption, "Need a time")
        self.assertIn("concrete time", missing_time.speech)
        self.assertEqual(len(self.repository.list_for_user("user-1")), 1)

    def test_queued_task_schedule_confirms_then_links_without_executing(self) -> None:
        task = self.queued_tasks.create(
            user_id="user-1",
            title="Fix the scheduler drift",
        )

        draft = self.runtime.respond(
            TerminalMessage(text="schedule task 1 for tomorrow 9am")
        )

        self.assertEqual(draft.caption, "Confirm task schedule")
        self.assertIn("Task due", draft.content)
        self.assertEqual(self.repository.list_for_user("user-1"), [])

        saved = self.runtime.respond(TerminalMessage(text="yes"))

        item = self.repository.list_for_user("user-1")[0]
        linked = self.queued_tasks.get(task.id)
        self.assertEqual(saved.caption, "Scheduled")
        self.assertEqual(item.kind, "scheduled_task")
        self.assertEqual(item.action, {"type": "task_due", "task_id": task.id})
        self.assertEqual(linked.status, "scheduled")
        self.assertEqual(linked.scheduled_item_id, item.id)

    def test_task_schedule_numbers_match_visible_queue_and_refuse_existing_clock(self) -> None:
        first = self.queued_tasks.create(
            user_id="user-1",
            title="Already clocked",
        )
        first_item = self.repository.create(
            user_id="user-1",
            kind="scheduled_task",
            spec_text="schedule task 1 for tomorrow 8am",
            schedule={"kind": "at", "at": "2026-07-14T08:00:00+02:00"},
            timezone=TIMEZONE,
            next_fire_at=datetime(2026, 7, 14, 6, tzinfo=UTC),
            action={"type": "task_due", "task_id": first.id},
        )
        self.queued_tasks.mark_scheduled(
            user_id="user-1",
            task_id=first.id,
            scheduled_item_id=first_item.id,
        )
        second = self.queued_tasks.create(
            user_id="user-1",
            title="Still queued",
        )

        listed = self.runtime.respond(TerminalMessage(text="show my queue"))
        draft = self.runtime.respond(
            TerminalMessage(text="schedule task 2 for tomorrow 9am")
        )

        self.assertIn("1. Already clocked", listed.content)
        self.assertIn("2. Still queued", listed.content)
        self.assertEqual(self.runtime.pending_schedule_draft.task_id, second.id)
        self.assertIn("Still queued", draft.content)

        self.runtime.respond(TerminalMessage(text="no"))
        refused = self.runtime.respond(
            TerminalMessage(text="schedule task 1 for tomorrow 10am")
        )

        self.assertEqual(refused.caption, "Task already scheduled")
        self.assertIn("Task 1 already has a clock", refused.speech)
        self.assertIsNone(self.runtime.pending_schedule_draft)

    def test_unparseable_time_is_truthful_and_does_not_persist(self) -> None:
        response = self.runtime.respond(
            TerminalMessage(text="remind me sometime-ish to call mom")
        )

        self.assertIn("concrete time", response.speech)
        self.assertEqual(self.repository.list_for_user("user-1"), [])

    def test_real_question_interrupts_confirmation(self) -> None:
        self.runtime.respond(TerminalMessage(text="remind me to call mom tomorrow at 9"))

        response = self.runtime.respond(TerminalMessage(text="what time is it?"))

        self.assertIsNone(self.runtime.pending_schedule_draft)
        self.assertNotEqual(response.caption, "Confirm schedule")
        self.assertEqual(self.repository.list_for_user("user-1"), [])

    def test_list_and_cancel_are_deterministic(self) -> None:
        self.runtime.respond(TerminalMessage(text="remind me to call mom tomorrow at 9"))
        self.runtime.respond(TerminalMessage(text="yes"))

        listed = self.runtime.respond(TerminalMessage(text="what's scheduled?"))
        cancelled = self.runtime.respond(TerminalMessage(text="cancel the 9am one"))

        self.assertIn("call mom", listed.content)
        self.assertEqual(cancelled.caption, "Cancelled")
        self.assertEqual(self.repository.list_for_user("user-1"), [])

    def test_explicit_temporal_memory_stays_a_note_not_a_schedule(self) -> None:
        response = self.runtime.respond(
            TerminalMessage(text="remember note: Call mom tomorrow at 9")
        )

        self.assertEqual(response.caption, "Memory")
        self.assertIn("not a scheduled reminder", response.speech)
        self.assertEqual(self.repository.list_for_user("user-1"), [])


if __name__ == "__main__":
    unittest.main()
