import sqlite3
import unittest

from server.assistant_api.runtime import (
    AssistantRuntime,
    respond_to_time_question,
)
from server.assistant_api.session import TerminalMessage
from server.reasoning.models import ReasoningResponse
from server.storage import (
    MemoryRepository,
    TaskRepository,
    UserRecord,
    UserRepository,
    initialize_database,
)


class FixedReasoningProvider:
    name = "fixed"

    def __init__(self, response: ReasoningResponse) -> None:
        self.response = response
        self.last_request = None

    def generate(self, request):
        self.last_request = request
        return self.response


def _db_connection():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    initialize_database(connection)
    UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
    return connection


class TimeQuestionTests(unittest.TestCase):
    def test_time_questions_get_server_clock_replies(self) -> None:
        from datetime import datetime

        moment = datetime(2026, 7, 7, 14, 5)
        response = respond_to_time_question("what time is it?", now=moment)

        self.assertIsNotNone(response)
        self.assertIn("14:05", response.speech)
        self.assertIn("Tuesday", response.speech)

    def test_date_questions_get_server_clock_replies(self) -> None:
        from datetime import datetime

        moment = datetime(2026, 7, 7, 14, 5)
        response = respond_to_time_question("what day is it", now=moment)

        self.assertIsNotNone(response)
        self.assertIn("Tuesday", response.speech)
        self.assertIn("July 7", response.speech)
        self.assertIn("2026", response.speech)

    def test_unrelated_phrases_fall_through(self) -> None:
        for phrase in ("how much time do we have", "one day it will work"):
            with self.subTest(phrase=phrase):
                self.assertIsNone(respond_to_time_question(phrase))

    def test_terminal_time_question_never_reaches_model(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="It's 3:14 PM!"))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="what time is it?"))

        self.assertIsNone(provider.last_request)
        self.assertNotIn("3:14", response.speech)


class ConnectorInventoryTests(unittest.TestCase):
    def test_inventory_question_returns_live_catalog(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="what connectors do i have"))

        self.assertIsNone(provider.last_request)
        self.assertIn("hoard", response.speech)
        self.assertIn("codex", (response.content or "").lower())
        self.assertIn("github", (response.content or "").lower())


class NaturalTaskStatusTests(unittest.TestCase):
    def test_current_task_question_reads_task_state(self) -> None:
        connection = _db_connection()
        self.addCleanup(connection.close)
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(
            reasoning_provider=provider,
            task_repository=TaskRepository(connection),
            task_user_id="user-1",
        )
        runtime.respond(TerminalMessage(text="/task start ship the demo"))

        response = runtime.respond(TerminalMessage(text="what is my current task?"))

        self.assertIsNone(provider.last_request)
        self.assertIn("ship the demo", response.content or "")

    def test_current_task_question_without_task_is_truthful(self) -> None:
        connection = _db_connection()
        self.addCleanup(connection.close)
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(
            reasoning_provider=provider,
            task_repository=TaskRepository(connection),
            task_user_id="user-1",
        )

        response = runtime.respond(TerminalMessage(text="what am i working on"))

        self.assertIsNone(provider.last_request)
        self.assertIn("No current task", response.speech)


class PendingNameInterruptionTests(unittest.TestCase):
    def _runtime(self):
        connection = _db_connection()
        self.addCleanup(connection.close)
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        return (
            AssistantRuntime(
                reasoning_provider=provider,
                memory_repository=MemoryRepository(connection),
                memory_user_id="user-1",
            ),
            provider,
        )

    def test_capability_question_interrupts_name_capture(self) -> None:
        runtime, provider = self._runtime()
        greeting = runtime.respond(TerminalMessage(text="hi"))
        self.assertIn("call you", greeting.speech)

        response = runtime.respond(
            TerminalMessage(text="what can you do right now?")
        )

        self.assertIsNone(provider.last_request)
        self.assertIn("collection", response.speech)
        self.assertNotIn("No name then", response.speech)
        self.assertIsNone(runtime.memory_book.recall_name())

    def test_plain_name_is_still_captured(self) -> None:
        runtime, _provider = self._runtime()
        runtime.respond(TerminalMessage(text="hi"))

        response = runtime.respond(TerminalMessage(text="Sam"))

        self.assertIn("Sam", response.speech)
        self.assertEqual(runtime.memory_book.recall_name(), "Sam")


if __name__ == "__main__":
    unittest.main()
