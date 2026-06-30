import sqlite3
import unittest

from server.assistant_api.runtime import AssistantRuntime, extract_user_name
from server.assistant_api.session import TerminalMessage
from server.reasoning.models import ReasoningResponse
from server.storage import (
    MemoryRepository,
    UserRecord,
    UserRepository,
    initialize_database,
)


class FixedReasoningProvider:
    name = "fixed"

    def __init__(self, speech: str) -> None:
        self.response = ReasoningResponse(speech=speech)
        self.last_request = None

    def generate(self, request):
        self.last_request = request
        return self.response


def _memory_runtime(provider: FixedReasoningProvider) -> tuple[AssistantRuntime, sqlite3.Connection]:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    initialize_database(connection)
    UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
    runtime = AssistantRuntime(
        reasoning_provider=provider,
        memory_repository=MemoryRepository(connection),
        memory_user_id="user-1",
    )
    return runtime, connection


class ExtractUserNameTests(unittest.TestCase):
    def test_pulls_name_from_common_phrasings(self) -> None:
        self.assertEqual(extract_user_name("Sam"), "Sam")
        self.assertEqual(extract_user_name("i'm sam"), "Sam")
        self.assertEqual(extract_user_name("my name is sam smith"), "Sam Smith")
        self.assertEqual(extract_user_name("call me Ada."), "Ada")

    def test_rejects_dodges_and_non_names(self) -> None:
        self.assertIsNone(extract_user_name("no"))
        self.assertIsNone(extract_user_name("why do you care"))
        self.assertIsNone(extract_user_name("i'm good"))
        self.assertIsNone(extract_user_name("fix this bug for me right now please"))


class NameFlowTests(unittest.TestCase):
    def test_first_greeting_asks_then_remembers_and_grounds_the_model(self) -> None:
        provider = FixedReasoningProvider("Model would answer.")
        runtime, connection = _memory_runtime(provider)
        try:
            ask = runtime.respond(TerminalMessage(text="hey"))
            self.assertIn("what should i call you", ask.speech.lower())
            self.assertIsNone(provider.last_request)  # model not invoked for the ask

            captured = runtime.respond(TerminalMessage(text="I'm Sam"))
            self.assertIn("Sam", captured.speech)

            # Name is durably stored and surfaced to the model on later turns.
            self.assertEqual(runtime.memory_book.recall_name(), "Sam")
            runtime.respond(TerminalMessage(text="why is conversation hard?"))
            system_prompt = provider.last_request.messages[0].content
            self.assertIn("The user's name is Sam", system_prompt)
        finally:
            connection.close()

    def test_does_not_ask_again_when_name_already_known(self) -> None:
        provider = FixedReasoningProvider("Hello there.")
        runtime, connection = _memory_runtime(provider)
        try:
            runtime.memory_book.remember_name("Ada")
            response = runtime.respond(TerminalMessage(text="hey"))
            # Greeting falls through to the model instead of re-asking the name.
            self.assertEqual(response.speech, "Hello there.")
            self.assertFalse(runtime.reflex_state.awaiting_name)
        finally:
            connection.close()

    def test_dodged_name_does_not_loop(self) -> None:
        provider = FixedReasoningProvider("Model answer.")
        runtime, connection = _memory_runtime(provider)
        try:
            runtime.respond(TerminalMessage(text="hi"))
            dodged = runtime.respond(TerminalMessage(text="no"))
            self.assertFalse(runtime.reflex_state.awaiting_name)
            self.assertIsNone(runtime.memory_book.recall_name())
            self.assertNotIn("call you", dodged.speech.lower())
        finally:
            connection.close()

    def test_unbound_runtime_keeps_plain_greeting(self) -> None:
        # No durable memory -> Blob should not ask for a name it cannot keep.
        provider = FixedReasoningProvider("Tiny hello.")
        runtime = AssistantRuntime(reasoning_provider=provider)
        response = runtime.respond(TerminalMessage(text="hey"))
        self.assertEqual(response.speech, "Tiny hello.")
        self.assertFalse(runtime.reflex_state.awaiting_name)


if __name__ == "__main__":
    unittest.main()
