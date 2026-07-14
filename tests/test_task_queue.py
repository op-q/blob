import sqlite3
import unittest

from server.assistant_api.runtime import AssistantRuntime
from server.assistant_api.session import TerminalMessage
from server.assistant_api.task_queue import parse_queue_command
from server.reasoning.models import ReasoningRequest, ReasoningResponse
from server.storage import (
    ProjectNoteRepository,
    ProjectRepository,
    QueuedTaskRepository,
    ScheduledItemRepository,
    UserRecord,
    UserRepository,
    initialize_database,
)


class FixedProvider:
    name = "fixed"

    def generate(self, _request: ReasoningRequest) -> ReasoningResponse:
        return ReasoningResponse(speech="Ordinary route kept moving.")


class TaskQueueConversationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(self.connection)
        self.user_repository = UserRepository(self.connection)
        self.user_repository.upsert(UserRecord(id="user-1", display_name="O"))
        self.tasks = QueuedTaskRepository(self.connection)
        self.schedules = ScheduledItemRepository(self.connection)
        self.projects = ProjectRepository(self.connection)
        self.runtime = AssistantRuntime(
            reasoning_provider=FixedProvider(),
            queued_task_repository=self.tasks,
            queued_task_user_id="user-1",
            scheduled_item_repository=self.schedules,
            schedule_user_id="user-1",
            project_repository=self.projects,
            project_note_repository=ProjectNoteRepository(self.connection),
            project_user_id="user-1",
            user_repository=self.user_repository,
        )

    def tearDown(self) -> None:
        self.connection.close()

    def test_add_list_complete_and_cancel_keep_text_and_cards(self) -> None:
        added = self.runtime.respond(
            TerminalMessage(text="add task Fix the wake flow: Keep the mic honest")
        )
        self.runtime.respond(TerminalMessage(text="queue task Write the release note"))
        listed = self.runtime.respond(TerminalMessage(text="show my queue"))
        completed = self.runtime.respond(TerminalMessage(text="complete task 1"))
        cancelled = self.runtime.respond(TerminalMessage(text="cancel task 1"))

        self.assertEqual(added.response_source, "server-queue")
        self.assertIn("Fix the wake flow", added.content)
        self.assertEqual(added.blocks[0]["type"], "feed")
        self.assertLess(
            listed.content.index("Fix the wake flow"),
            listed.content.index("Write the release note"),
        )
        self.assertIn("[done]", completed.content)
        self.assertIn("Fix the wake flow", completed.content)
        self.assertIn("[cancelled]", cancelled.content)
        self.assertIn("Write the release note", cancelled.content)
        self.assertEqual(self.tasks.list_for_user("user-1"), [])

    def test_queue_add_inside_project_stores_project_target(self) -> None:
        self.runtime.respond(TerminalMessage(text="create project Blob"))

        response = self.runtime.respond(
            TerminalMessage(text="add Fix scheduler drift to my task queue")
        )

        task = self.tasks.list_for_user("user-1")[0]
        self.assertEqual(task.project_id, self.runtime.current_project().id)
        self.assertEqual(response.current_project, "Blob")

    def test_cancel_detector_regression_phrases_are_not_queue_commands(self) -> None:
        phrases = (
            "delete the note about milk",
            "cancel the codex task",
            "stop the current task",
            "remove the github connector",
        )

        for phrase in phrases:
            with self.subTest(phrase=phrase):
                self.assertIsNone(parse_queue_command(phrase))
                response = self.runtime.respond(TerminalMessage(text=phrase))
                self.assertNotIn(
                    response.response_source,
                    {"server-queue", "server-schedule"},
                )
        self.assertEqual(self.tasks.list_for_user("user-1"), [])

    def test_whats_banked_works_without_any_schedule(self) -> None:
        empty = self.runtime.respond(TerminalMessage(text="what's banked?"))
        self.tasks.create(user_id="user-1", title="Review the retry path")
        listed = self.runtime.respond(TerminalMessage(text="what's banked"))

        self.assertEqual(empty.response_source, "server-banked-tasks")
        self.assertEqual(empty.content, "No queued tasks.")
        self.assertIn("Review the retry path", listed.content)
        self.assertIn("yes to run task 1", listed.speech.lower())
        self.assertIn("run task N", listed.speech)
        self.assertNotIn("Review the retry path", listed.speech)
        self.assertEqual(listed.blocks[0]["type"], "feed")
        self.assertEqual(len(self.schedules.list_for_user("user-1")), 0)


if __name__ == "__main__":
    unittest.main()
