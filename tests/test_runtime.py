import unittest
import sqlite3
import sys
import tempfile
from pathlib import Path

from server.reasoning.models import (
    ConversationMessage,
    MessageRole,
    OfflineReasoningProvider,
    ReasoningRequest,
    ReasoningResponse,
)
from server.assistant_api.runtime import AssistantRuntime, freshen_repeated_speech
from server.assistant_api.session import FaceState, TerminalMessage
from server.connectors.services import (
    ServiceAction,
    ServiceRegistry,
    ServiceRequest,
    ServiceResult,
)
from server.storage import (
    ConnectorRepository,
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
        self.last_request: ReasoningRequest | None = None

    def generate(self, request: ReasoningRequest) -> ReasoningResponse:
        self.last_request = request
        return self.response


class SequenceReasoningProvider:
    name = "sequence"

    def __init__(self, speeches: tuple[str, ...]) -> None:
        self.speeches = list(speeches)
        self.requests: list[ReasoningRequest] = []

    @property
    def last_request(self) -> ReasoningRequest | None:
        if not self.requests:
            return None

        return self.requests[-1]

    def generate(self, request: ReasoningRequest) -> ReasoningResponse:
        self.requests.append(request)
        if not self.speeches:
            return ReasoningResponse(speech="")

        return ReasoningResponse(speech=self.speeches.pop(0))


class BrokenReasoningProvider:
    name = "broken"

    def generate(self, request: ReasoningRequest) -> ReasoningResponse:
        raise RuntimeError("provider fell over")


class CountingReasoningProvider:
    name = "counting"

    def __init__(self) -> None:
        self.requests: list[ReasoningRequest] = []

    def generate(self, request: ReasoningRequest) -> ReasoningResponse:
        self.requests.append(request)
        return ReasoningResponse(speech=f"Answer number {len(self.requests)}.")


class RuntimeTests(unittest.TestCase):
    def test_runtime_uses_reasoning_provider_without_exposing_application_control(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(
                speech="I can help with that.",
                suggested_face_state=FaceState.WAKING,
            )
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="help me plan"))

        self.assertEqual(response.speech, "I can help with that.")
        self.assertEqual(response.face_state, FaceState.SPEAKING)

    def test_runtime_can_handle_open_ended_discussion(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Let us discuss it."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="why is this hard?"))

        self.assertEqual(response.speech, "Let us discuss it.")

    def test_runtime_regenerates_repeated_open_prompt(self) -> None:
        provider = CountingReasoningProvider()
        runtime = AssistantRuntime(reasoning_provider=provider)

        first = runtime.respond(TerminalMessage(text="why is this hard?"))
        second = runtime.respond(TerminalMessage(text="why is this hard?"))

        self.assertEqual(len(provider.requests), 2)
        self.assertEqual(first.speech, "Answer number 1.")
        self.assertEqual(second.speech, "Answer number 2.")

    def test_runtime_does_not_cache_greeting_pings(self) -> None:
        provider = SequenceReasoningProvider(("Tiny hello.", "Again hello."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        first = runtime.respond(TerminalMessage(text="hey"))
        second = runtime.respond(TerminalMessage(text="hey"))

        self.assertEqual(first.speech, "Tiny hello.")
        self.assertEqual(second.speech, "Again hello.")
        self.assertEqual(len(provider.requests), 2)

    def test_runtime_manual_memory_command_stores_and_lists_memory(self) -> None:
        runtime = AssistantRuntime()

        stored = runtime.respond(
            TerminalMessage(
                text="remember preference: User likes short answers with fresh wording."
            )
        )
        listed = runtime.respond(TerminalMessage(text="memory"))

        self.assertIn("Stored preference", stored.speech)
        self.assertNotIn("wording..", stored.speech)
        self.assertIn("fresh wording", listed.speech)

    def test_runtime_captures_repeat_wording_preference_as_memory(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Understood."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        runtime.respond(
            TerminalMessage(
                text=(
                    "blob never should answer the exact same; structure a new "
                    "sentence like regular humans do"
                )
            )
        )

        memory_lines = runtime.memory_book.summary_lines()
        self.assertTrue(any("repeated wording" in line for line in memory_lines))

    def test_runtime_includes_relevant_memory_in_model_prompt(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Ready."))
        runtime = AssistantRuntime(reasoning_provider=provider)
        runtime.respond(
            TerminalMessage(
                text=(
                    "blob never should answer the exact same; structure a new "
                    "sentence like regular humans do"
                )
            )
        )

        runtime.respond(TerminalMessage(text="why is conversation hard?"))

        self.assertIsNotNone(provider.last_request)
        system_prompt = provider.last_request.messages[0].content
        self.assertIn("Server memory brief:", system_prompt)
        self.assertIn("User dislikes repeated wording", system_prompt)

    def test_runtime_searches_and_forgets_memory(self) -> None:
        runtime = AssistantRuntime()
        runtime.respond(
            TerminalMessage(text="remember preference: User likes fresh wording.")
        )

        searched = runtime.respond(TerminalMessage(text="memory search wording"))
        forgotten = runtime.respond(TerminalMessage(text="forget memory wording"))
        listed = runtime.respond(TerminalMessage(text="memory"))

        self.assertIn("fresh wording", searched.speech)
        self.assertIn("Archived 1 memory item", forgotten.speech)
        self.assertNotIn("fresh wording", listed.speech)

    def test_runtime_persists_memory_when_repository_is_bound(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        repository = MemoryRepository(connection)

        first_runtime = AssistantRuntime(
            memory_repository=repository,
            memory_user_id="user-1",
        )
        first_runtime.respond(
            TerminalMessage(text="remember preference: User wants fresh wording.")
        )

        second_runtime = AssistantRuntime(
            memory_repository=repository,
            memory_user_id="user-1",
        )
        listed = second_runtime.respond(TerminalMessage(text="memory"))

        self.assertIn("fresh wording", listed.speech)

        connection.close()

    def test_runtime_task_commands_create_update_and_format_packet(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        task_repository = TaskRepository(connection)
        runtime = AssistantRuntime(
            task_repository=task_repository,
            task_user_id="user-1",
        )

        try:
            started = runtime.respond(
                TerminalMessage(text="/task start Build the operator loop.")
            )
            runtime.respond(TerminalMessage(text="/task scope server task capsule"))
            runtime.respond(TerminalMessage(text="/task next add tests"))
            runtime.respond(TerminalMessage(text="/task budget one hour"))
            logged = runtime.respond(TerminalMessage(text="/task log Created storage."))
            status = runtime.respond(TerminalMessage(text="/task"))
            packet = runtime.respond(TerminalMessage(text="/task packet"))
            codex_packet = runtime.respond(TerminalMessage(text="/task packet codex"))
            claude_packet = runtime.respond(TerminalMessage(text="/task handoff claude"))

            self.assertIn("Current task: Build the operator loop.", started.speech)
            self.assertIn("Logged: Created storage.", logged.speech)
            self.assertIn("server task capsule", status.speech)
            self.assertIn("add tests", status.speech)
            self.assertIn("Created storage.", status.speech)
            self.assertIn("Objective:\nBuild the operator loop.", packet.speech)
            self.assertIn("Approval required:", packet.speech)
            self.assertIn("saves/blob-version-history.md", packet.speech)
            self.assertIn("Agent target: Codex", codex_packet.speech)
            self.assertIn("Agent target: Claude", claude_packet.speech)
        finally:
            connection.close()

    def test_runtime_includes_current_task_in_model_prompt_and_components(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        task_repository = TaskRepository(connection)
        task_repository.create_current(
            user_id="user-1",
            objective="Build the desktop operator loop.",
            scope="apps/desktop direction",
            next_action="Expose task state.",
            budget="one hour",
        )
        provider = FixedReasoningProvider(ReasoningResponse(speech="I see the work."))
        runtime = AssistantRuntime(
            reasoning_provider=provider,
            task_repository=task_repository,
            task_user_id="user-1",
        )

        try:
            response = runtime.respond(TerminalMessage(text="what should we do next?"))
            components = runtime.respond(TerminalMessage(text="/components"))

            self.assertEqual(response.speech, "I see the work.")
            self.assertIsNotNone(provider.last_request)
            system_message = provider.last_request.messages[0].content
            self.assertIn("Server current task:", system_message)
            self.assertIn("Build the desktop operator loop.", system_message)
            self.assertIn("Expose task state.", system_message)
            self.assertIn("task.current [task]", components.speech)
        finally:
            connection.close()

    def test_runtime_falls_back_when_reasoning_provider_returns_empty_boilerplate(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="I am here, but Ollama returned an empty response.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="why is this hard?"))

        self.assertIn("too many pieces are trying to enter one door", response.speech)
        self.assertNotIn("Ollama returned an empty response", response.speech)

    def test_runtime_falls_back_when_reasoning_provider_raises(self) -> None:
        runtime = AssistantRuntime(reasoning_provider=BrokenReasoningProvider())

        response = runtime.respond(TerminalMessage(text="why is this hard?"))

        self.assertIn("too many pieces are trying to enter one door", response.speech)

    def test_directed_reflex_uses_fallback_when_provider_returns_empty_boilerplate(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="I am here, but Ollama returned an empty response.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="hi"))

        self.assertEqual(response.speech, "Hey.")

    def test_runtime_passes_available_service_names_to_reasoning_provider(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Ready."))
        registry = ServiceRegistry()
        registry.register(
            FakeConnector(
                name="calendar",
                actions=(
                    ServiceAction(
                        name="list_events",
                        description="List upcoming calendar events.",
                    ),
                ),
            )
        )
        runtime = AssistantRuntime(reasoning_provider=provider, service_registry=registry)

        runtime.respond(TerminalMessage(text="what is on my calendar?"))

        self.assertIsNotNone(provider.last_request)
        self.assertEqual(provider.last_request.available_services, ["calendar"])

    def test_runtime_passes_likely_connector_need_to_reasoning_provider(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Ready."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        runtime.respond(TerminalMessage(text="create a github issue for this"))

        self.assertIsNotNone(provider.last_request)
        self.assertEqual(provider.last_request.likely_services, ["github"])

    def test_runtime_passes_project_work_scope_to_reasoning_provider(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Ready."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        runtime.respond(TerminalMessage(text="build the mobile app"))

        self.assertIsNotNone(provider.last_request)
        self.assertEqual(provider.last_request.work_scope, "project")
        self.assertFalse(provider.last_request.explicit_work_capture)

    def test_runtime_includes_work_model_rules_in_system_prompt(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Ready."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        runtime.respond(TerminalMessage(text="build the Blob app"))

        self.assertIsNotNone(provider.last_request)
        system_message = provider.last_request.messages[0].content
        self.assertIn("Do not suggest tasks unless the user asks", system_message)
        self.assertIn("Do not recommend a project every time", system_message)

    def test_runtime_handles_repeated_greetings_as_blob_reflex(self) -> None:
        provider = SequenceReasoningProvider(
            ("Tiny hello.", "Again hello.", "Yep. Still lit.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        first = runtime.respond(TerminalMessage(text="hey"))
        second = runtime.respond(TerminalMessage(text="hey"))
        third = runtime.respond(TerminalMessage(text="hey"))

        self.assertEqual(first.speech, "Tiny hello.")
        self.assertEqual(second.speech, "Again hello.")
        self.assertEqual(third.speech, "Yep. Still lit.")
        self.assertEqual(len(provider.requests), 3)
        self.assertIn(
            "Situation: many repeated greetings",
            provider.last_request.messages[0].content,
        )

    def test_runtime_handles_boredom_as_blob_reflex(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="Tiny mission. Touch one small thing.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="well i dont know. i am bored"))

        self.assertEqual(response.speech, "Tiny mission. Touch one small thing.")
        self.assertIsNotNone(provider.last_request)
        self.assertIn("Situation: user is bored", provider.last_request.messages[0].content)

    def test_runtime_handles_apology_without_dragging_conversation(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="No need to apologize.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="ok sorry"))

        self.assertEqual(response.speech, "All good.")
        self.assertIsNotNone(provider.last_request)

    def test_runtime_handles_personality_complaint_as_tuning(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="How can I be more interesting?")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(text="you are too much like a boring bot")
        )

        self.assertEqual(response.speech, "Noted. Less smooth. More Blob.")
        self.assertIsNotNone(provider.last_request)
        self.assertIn(
            "Situation: personality feedback",
            provider.last_request.messages[0].content,
        )

    def test_runtime_handles_boring_llm_complaint(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Got it!"))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(text="idk just behave like a fun bot. i hate the boring LLM")
        )

        self.assertEqual(response.speech, "Yeah. Less polished mush. More actual Blob.")
        self.assertIsNotNone(provider.last_request)

    def test_runtime_handles_bland_wall_complaint(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="Flat surface detected. Adding small robot edges.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(
                text="you should be more fun. you feel like a bland wall."
            )
        )

        self.assertEqual(
            response.speech,
            "Flat surface detected. Adding small robot edges.",
        )
        self.assertIsNotNone(provider.last_request)
        self.assertIn(
            "Situation: personality feedback: too bland",
            provider.last_request.messages[0].content,
        )

    def test_runtime_handles_welp_without_improv_prompting(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Tiny cliff."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="welp"))

        self.assertEqual(response.speech, "Tiny cliff.")
        self.assertIsNotNone(provider.last_request)
        self.assertIn(
            "Situation: tiny verbal shrug",
            provider.last_request.messages[0].content,
        )
        self.assertIn(
            "Do not ask what is wrong",
            provider.last_request.messages[0].content,
        )

    def test_runtime_handles_laughter_simply(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Small laugh accepted."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="xD"))

        self.assertEqual(response.speech, "Small laugh accepted.")
        self.assertIsNotNone(provider.last_request)

    def test_runtime_handles_tiny_unclear_input_without_interview_mode(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="Would you like to start a conversation?")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="gi"))

        self.assertIn("sideways", response.speech)
        self.assertNotIn("missed it", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_handles_response_praise(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="Marked. That shape works.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="well that is a good response"))

        self.assertEqual(response.speech, "Marked. That shape works.")
        self.assertIsNotNone(provider.last_request)

    def test_runtime_handles_identity_without_self_reflection(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="I am awkward."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="who are you"))

        self.assertEqual(response.speech, "Blob. You woke me up.")
        self.assertNotIn("awkward", response.speech)
        self.assertIsNotNone(provider.last_request)

    def test_runtime_answers_capability_question_as_work_operator(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="I'm an assistant of sorts.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(text="i was just curious what you do")
        )

        self.assertIn("turn talk into work", response.speech)
        self.assertIn("connectors", response.speech)
        self.assertNotIn("assistant of sorts", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_answers_work_help_without_interviewing(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="What kind of work do you do?")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(text="i heard you could help with work related things")
        )

        self.assertIn("turn talk into work", response.speech)
        self.assertNotIn("What kind of work", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_handles_general_help_without_interviewing(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="What's going on?")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="i need some help"))

        self.assertIn("Small rescue mode", response.speech)
        self.assertIn("connect app", response.speech)
        self.assertNotIn("What's going on", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_handles_lost_project_as_small_handle(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="Feeling lost can be frustrating.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(text="i feel lost on this project i am working on")
        )

        self.assertIn("Lost-project mode", response.speech)
        self.assertIn("goal, blocker, or next file", response.speech)
        self.assertNotIn("frustrating", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_handles_tech_help_as_code_lane(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="Next.js can be overwhelming.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(text="not python but like next js and other stuff")
        )

        self.assertIn("Code-help lane", response.speech)
        self.assertIn("Paste the error, file, or goal", response.speech)
        self.assertNotIn("overwhelming", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_gives_small_starting_point(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="Tell me what has been on your mind lately.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="ok where do i start?"))

        self.assertIn("First pick one small job", response.speech)
        self.assertIn("draft email", response.speech)
        self.assertIn("connect app", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_guides_new_user_getting_started(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="What brings you here today?")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="how do i get started"))

        self.assertIn("First pick one small job", response.speech)
        self.assertIn("schedule meeting", response.speech)
        self.assertIn("Say it messy", response.speech)
        self.assertNotIn("What brings you here", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_guides_onboarding_email_choice(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="What kind of email is this?")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        runtime.respond(TerminalMessage(text="new user how does this work"))
        response = runtime.respond(TerminalMessage(text="email"))

        self.assertIn("Email lane", response.speech)
        self.assertIn("recipient", response.speech)
        self.assertIn("raw facts", response.speech)
        self.assertIn("Outlook", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_guides_onboarding_connector_choice(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="Let's dive into connectors.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        runtime.respond(TerminalMessage(text="how do i use blob"))
        response = runtime.respond(TerminalMessage(text="connect app"))

        self.assertIn("Connector lane", response.speech)
        self.assertIn("Name the app", response.speech)
        self.assertIn("docs, scopes, and risk", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_slash_connect_shows_connector_commands(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Fallback sludge."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="/connect"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("/connect connector <name>", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_treats_natural_model_question_as_chat(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Yes. The model is active."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="are you using a model"))

        self.assertEqual(response.speech, "Yes. The model is active.")
        self.assertIsNotNone(provider.last_request)

    def test_runtime_handles_frustration_without_repeated_fallback_sludge(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(
                speech=(
                    "I am not sure yet, but I can work with that. Give me one more "
                    "detail or tell me what outcome you want, and I will help shape it."
                )
            )
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        first = runtime.respond(TerminalMessage(text="idk"))
        frustrated = runtime.respond(TerminalMessage(text="fuck you"))
        next_response = runtime.respond(TerminalMessage(text="but you are using a model"))

        self.assertIn("Then I will pick", first.speech)
        self.assertNotIn("I am not sure yet", first.speech)
        self.assertNotIn("Give me one more detail", first.speech)
        self.assertEqual(frustrated.face_state, FaceState.CONCERNED)
        self.assertIn("pamphlet-brain", frustrated.speech)
        self.assertNotIn("Same shape", frustrated.speech)
        self.assertNotIn("Same idea", next_response.speech)
        self.assertNotEqual(next_response.caption, "Mode")

    def test_repeat_freshening_does_not_expose_meta_labels(self) -> None:
        speech = "I will pick the nearest edge and work from there."

        freshened = freshen_repeated_speech(speech, seen_count=1)

        self.assertEqual(freshened, speech)
        self.assertNotIn("Same shape", freshened)
        self.assertNotIn("Same idea", freshened)

    def test_runtime_guides_onboarding_routine_choice_without_project(self) -> None:
        runtime = AssistantRuntime(
            reasoning_provider=FixedReasoningProvider(ReasoningResponse(speech="Nope."))
        )

        runtime.respond(TerminalMessage(text="first time here"))
        response = runtime.respond(TerminalMessage(text="routine"))

        self.assertIn("Routine lane", response.speech)
        self.assertIn("Daily weather", response.speech)
        self.assertIn("no project needed", response.speech)

    def test_runtime_guides_news_updates_after_generic_help(self) -> None:
        runtime = AssistantRuntime(
            reasoning_provider=FixedReasoningProvider(ReasoningResponse(speech="Nope."))
        )

        runtime.respond(TerminalMessage(text="i need some help"))
        response = runtime.respond(
            TerminalMessage(text="well i need to keep better track of the news")
        )

        self.assertEqual(response.caption, "News updates")
        self.assertIn("News tracking", response.speech)
        self.assertIn("global routine", response.speech)
        self.assertIn("urgency threshold", response.speech)
        self.assertNotIn("Project lane", response.speech)

    def test_runtime_handles_live_news_updates_without_looping(self) -> None:
        runtime = AssistantRuntime(
            reasoning_provider=FixedReasoningProvider(ReasoningResponse(speech="Nope."))
        )

        runtime.respond(TerminalMessage(text="i need some help"))
        runtime.respond(TerminalMessage(text="i need to keep better track of the news"))
        response = runtime.respond(
            TerminalMessage(text="i want some live updates throughout the day")
        )

        self.assertEqual(response.caption, "News updates")
        self.assertIn("live news alerts", response.speech)
        self.assertIn("push notifications", response.speech)
        self.assertIn("news + notification connectors", response.speech)

    def test_runtime_freshens_repeated_news_update_reply(self) -> None:
        runtime = AssistantRuntime(
            reasoning_provider=FixedReasoningProvider(ReasoningResponse(speech="Nope."))
        )

        runtime.respond(TerminalMessage(text="i need to keep better track of the news"))
        first = runtime.respond(
            TerminalMessage(text="i want some live updates throughout the day")
        )
        second = runtime.respond(
            TerminalMessage(text="i want some live updates throughout the day")
        )

        self.assertNotEqual(second.speech, first.speech)
        self.assertIn("live news", second.speech.lower())
        self.assertIn("connectors", second.speech.lower())

    def test_runtime_handles_project_pushback_without_entering_project_lane(self) -> None:
        runtime = AssistantRuntime(
            reasoning_provider=FixedReasoningProvider(ReasoningResponse(speech="Nope."))
        )

        runtime.respond(TerminalMessage(text="i need some help"))
        response = runtime.respond(
            TerminalMessage(
                text="and why do you bring up project everytime, i dont want any of that"
            )
        )

        self.assertEqual(response.caption, "No project")
        self.assertIn("No project", response.speech)
        self.assertIn("global routine", response.speech)
        self.assertNotIn("Project lane", response.speech)

    def test_runtime_answers_stuck_during_news_setup(self) -> None:
        runtime = AssistantRuntime(
            reasoning_provider=FixedReasoningProvider(ReasoningResponse(speech="Nope."))
        )

        runtime.respond(TerminalMessage(text="i need to keep better track of the news"))
        response = runtime.respond(TerminalMessage(text="are you stuck?"))

        self.assertEqual(response.caption, "Stuck")
        self.assertIn("missing piece", response.speech)
        self.assertIn("connector", response.speech)
        self.assertIn("activity log", response.speech)

    def test_runtime_capability_answer_names_current_working_surfaces(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="I can do anything."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="what can you do"))

        self.assertEqual(response.caption, "Capability")
        self.assertIn("active model", response.speech)
        self.assertIn("local notes", response.speech)
        self.assertIn("connector status", response.speech)
        self.assertIn("activity logs and approvals", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_explains_terminal_context_without_offline_essay(self) -> None:
        runtime = AssistantRuntime(
            reasoning_provider=FixedReasoningProvider(ReasoningResponse(speech="Nope."))
        )

        response = runtime.respond(TerminalMessage(text="terminal?"))

        self.assertEqual(response.caption, "Terminal")
        self.assertIn("temporary text shell", response.speech)
        self.assertIn("live WebSocket", response.speech)
        self.assertNotIn("offline discussion provider", response.speech)

    def test_offline_runtime_uses_directed_status_fallback(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(TerminalMessage(text="whats up"))

        self.assertEqual(response.caption, "Here")
        self.assertIn("terminal", response.speech)
        self.assertNotIn("What are we working on", response.speech)

    def test_runtime_starts_email_work_from_raw_facts_and_voice(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="Let's break this down into smaller chunks.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(
                text=(
                    "i want some help with emailing, i hate coming up with a "
                    "good corporate way to write emails"
                )
            )
        )

        self.assertIn("raw facts", response.speech)
        self.assertIn("your normal tone", response.speech)
        self.assertIn("office fog", response.speech)
        self.assertNotIn("break this down", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_email_start_uses_active_email_topic(self) -> None:
        runtime = AssistantRuntime(
            reasoning_provider=FixedReasoningProvider(ReasoningResponse(speech="Nope."))
        )

        runtime.respond(TerminalMessage(text="i want help writing emails"))
        response = runtime.respond(TerminalMessage(text="yes how can i start"))

        self.assertIn("who it is for", response.speech)
        self.assertIn("raw stats", response.speech)

    def test_runtime_handles_excel_outlook_request_as_connector_gap(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(
                speech=(
                    "I don't have direct access to Excel files or Outlook's "
                    "functionality."
                )
            )
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(
                text=(
                    "can you read it and send a email from my outlook? all the "
                    "data is in excel sheet"
                )
            )
        )

        self.assertIn("Excel and Outlook are not connected yet", response.speech)
        self.assertIn("ask before sending", response.speech)
        self.assertNotIn("don't have direct access", response.speech.lower())
        self.assertIsNone(provider.last_request)

    def test_runtime_corrects_external_tool_denial(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(
                speech=(
                    "I don't have the ability to physically interact with external "
                    "tools like Excel or Outlook."
                )
            )
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(text="can you send this through notion later")
        )

        self.assertIn("Blob can connect tools", response.speech)
        self.assertIn("server connectors", response.speech)
        self.assertIsNotNone(provider.last_request)

    def test_runtime_answers_external_tool_challenge_as_connector_model(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="I think there might be some confusion here!")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(text="but i heard you can connect external tools")
        )

        self.assertIn("server connectors", response.speech)
        self.assertIn("docs, scopes, and risk", response.speech)
        self.assertNotIn("confusion", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_guides_github_codex_connector_setup(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="I cannot access your repository.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(
                text=(
                    "please connect to my github repo and maybe setup all the "
                    "stuff there. can i give you access to my codex aswell?"
                )
            )
        )

        self.assertIn("GitHub can start read-only", response.speech)
        self.assertIn("Codex or MCP", response.speech)
        self.assertIn("connector doc", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_explains_how_to_get_connector_docs_and_scopes(self) -> None:
        runtime = AssistantRuntime(
            reasoning_provider=FixedReasoningProvider(ReasoningResponse(speech="Nope."))
        )

        runtime.respond(
            TerminalMessage(text="connect my github repo and codex")
        )
        response = runtime.respond(TerminalMessage(text="ok how do we get those?"))

        self.assertIn("connector doc", response.speech)
        self.assertIn("docs URL", response.speech)
        self.assertIn("read-only first", response.speech)

    def test_runtime_handles_mcp_claim_without_self_installing(self) -> None:
        runtime = AssistantRuntime(
            reasoning_provider=FixedReasoningProvider(
                ReasoningResponse(speech="I can set that up on my own.")
            )
        )

        runtime.respond(TerminalMessage(text="connect external tools"))
        response = runtime.respond(
            TerminalMessage(
                text="i heard you can learn by yourself and setup codex and chatgpt via mcp"
            )
        )

        self.assertIn("MCP can be a connector path", response.speech)
        self.assertIn("does not self-install", response.speech)
        self.assertIsNone(runtime.reasoning_provider.last_request)

    def test_runtime_handles_awake_blob_ping(self) -> None:
        provider = SequenceReasoningProvider(("Tiny blink.", "Still me."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        first = runtime.respond(TerminalMessage(text="blob"))
        second = runtime.respond(TerminalMessage(text="blob"))

        self.assertEqual(first.speech, "Tiny blink.")
        self.assertEqual(second.speech, "Still me.")
        self.assertEqual(len(provider.requests), 2)

    def test_runtime_handles_trust_moment_without_therapy_voice(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="No judgments."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="blob, can i tell you something?"))

        self.assertEqual(response.speech, "Yes. Put it here.")
        self.assertNotIn("judgments", response.speech)
        self.assertIsNotNone(provider.last_request)

    def test_runtime_handles_friend_comment_without_emotional_self_reflection(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="That means a lot to me.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="you are a good friend"))

        self.assertEqual(response.speech, "Good. I will keep doing friend things.")
        self.assertNotIn("means a lot", response.speech)
        self.assertIsNotNone(provider.last_request)

    def test_runtime_falls_back_when_directed_reply_is_generic_llm_voice(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="What's on your mind?")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="hey"))

        self.assertEqual(response.speech, "Hey.")
        self.assertIsNotNone(provider.last_request)
        self.assertIn(
            "Directed Conversation Reflex",
            provider.last_request.messages[0].content,
        )

    def test_runtime_falls_back_when_directed_reply_self_describes_blob(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="I am a quirky awkward robot friend.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="who are you"))

        self.assertEqual(response.speech, "Blob. You woke me up.")
        self.assertNotIn("awkward", response.speech)
        self.assertIsNotNone(provider.last_request)

    def test_runtime_handles_wrapper_question_without_saying_wrapper_is_fine(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="No. Not really."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(text="is it bad if blob is just a wrapper?")
        )

        self.assertIn("Wrapper-only Blob is bad", response.speech)
        self.assertNotIn("No. Not really", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_handles_weather_routine_without_hallucinating_weather(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Here is the forecast."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="give me the weather every morning"))

        self.assertIn("global routine", response.speech)
        self.assertIn("weather connector", response.speech)
        self.assertNotIn("forecast", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_captures_location_for_pending_routine_without_live_weather(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="Here is the weather for Stockholm.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        runtime.respond(
            TerminalMessage(
                text="tell me the trending news and weather at 8 every morning"
            )
        )
        response = runtime.respond(TerminalMessage(text="stockholm"))

        self.assertIn("stockholm noted", response.speech.lower())
        self.assertIn("Still no live weather", response.speech)
        self.assertIn("Need connectors and scheduler", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_admits_missing_live_check_for_pending_routine(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="You can check online.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        runtime.respond(
            TerminalMessage(text="tell me weather and news every morning")
        )
        response = runtime.respond(TerminalMessage(text="oh so you cant even check"))

        self.assertIn("Correct", response.speech)
        self.assertIn("No connector result", response.speech)
        self.assertIn("draft the routine spec", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_drafts_scheduled_job_instead_of_creating_it(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="I can set up a recurring check.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        runtime.respond(TerminalMessage(text="weather and news every morning"))
        response = runtime.respond(TerminalMessage(text="can you setup a scheduled job then?"))

        self.assertIn("Not created yet", response.speech)
        self.assertIn("weather connector", response.speech)
        self.assertIn("worker", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_yes_after_schedule_request_returns_draft_not_created_routine(self) -> None:
        runtime = AssistantRuntime(
            reasoning_provider=FixedReasoningProvider(
                ReasoningResponse(speech="I've created a new routine.")
            )
        )

        runtime.respond(TerminalMessage(text="weather and news every morning"))
        runtime.respond(TerminalMessage(text="stockholm"))
        runtime.respond(TerminalMessage(text="can you setup a scheduled job then?"))
        response = runtime.respond(TerminalMessage(text="yes"))

        self.assertIn("Draft only", response.speech)
        self.assertIn("location stockholm", response.speech.lower())
        self.assertIn("Needs routine DB", response.speech)

    def test_runtime_corrects_fake_routine_creation_callout(self) -> None:
        runtime = AssistantRuntime(
            reasoning_provider=FixedReasoningProvider(ReasoningResponse(speech="Nope."))
        )

        runtime.respond(TerminalMessage(text="weather and news every morning"))
        response = runtime.respond(
            TerminalMessage(
                text="ok but you dont even have a database setup, how did you create a scheduled routine"
            )
        )

        self.assertIn("Correct", response.speech)
        self.assertIn("did not create a scheduled routine", response.speech)
        self.assertIn("database storage", response.speech)

    def test_runtime_continues_after_routine_correction(self) -> None:
        runtime = AssistantRuntime(
            reasoning_provider=FixedReasoningProvider(ReasoningResponse(speech="Nope."))
        )

        runtime.respond(TerminalMessage(text="weather and news every morning"))
        response = runtime.respond(
            TerminalMessage(text="ok and? you cant just say stuff like that and then go quiet")
        )

        self.assertIn("Next move is concrete", response.speech)
        self.assertIn("scheduler worker", response.speech)
        self.assertIn("draft only", response.speech)

    def test_runtime_guard_corrects_fake_routine_creation_from_model(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(
                speech=(
                    "I've created a new routine called Stockholm Daily Brief. "
                    "This will trigger every morning."
                )
            )
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="talk about routines"))

        self.assertEqual(
            response.speech,
            "Correction. I did not create a routine or scheduled job. No scheduler result yet.",
        )
        self.assertIsNotNone(provider.last_request)

    def test_runtime_handles_agenda_without_calendar_access(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="You have options."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="whats on the agenda today"))

        self.assertIn("I do not have your agenda yet", response.speech)
        self.assertIn("calendar connector", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_handles_pinterest_as_unconnected_connector(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Searching Pinterest."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(text="sorry i meant pinterest")
        )

        self.assertIn("Pinterest is not connected yet", response.speech)
        self.assertNotIn("No sorry needed", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_handles_image_request_without_fake_searching(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="I've found a few boards.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(
                text="can you give me some images of samurais with animalistic appearance"
            )
        )

        self.assertIn("I cannot fetch images yet", response.speech)
        self.assertIn("mythical animal samurai armor", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_handles_visual_filter_after_image_request(self) -> None:
        runtime = AssistantRuntime(
            reasoning_provider=FixedReasoningProvider(ReasoningResponse(speech="Nope."))
        )
        runtime.respond(
            TerminalMessage(
                text="can you give me some images of samurais with animalistic appearance"
            )
        )

        response = runtime.respond(TerminalMessage(text="mythical"))

        self.assertIn("Good filter", response.speech)
        self.assertIn("Still no image fetch", response.speech)

    def test_runtime_corrects_model_tool_claims_without_tool_results(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(
                speech="I've found a few Pinterest boards with mythical samurai images."
            )
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="talk about inspiration"))

        self.assertEqual(
            response.speech,
            "Correction. I do not have a tool result for that yet. No fake searching.",
        )
        self.assertIsNotNone(provider.last_request)

    def test_runtime_handles_lying_callout_directly(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="I did not mean to."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="why are you lying"))

        self.assertIn("Bad output", response.speech)
        self.assertIn("No fake searching", response.speech)
        self.assertIsNone(provider.last_request)

    def test_runtime_answers_project_question_directly(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="It depends."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="should this app be a project"))

        self.assertIn("if you mean Blob", response.speech)
        self.assertIn("code, connectors, decisions", response.speech)
        self.assertIsNone(provider.last_request)

    def test_offline_reasoning_always_answers_instead_of_echoing(self) -> None:
        provider = OfflineReasoningProvider()

        response = provider.generate(
            ReasoningRequest(
                messages=[
                    ConversationMessage(role=MessageRole.USER, content="make this better"),
                ]
            )
        )

        self.assertIn("First cut", response.speech)
        self.assertNotEqual(response.speech, "make this better")

    def test_offline_reasoning_handles_greetings_naturally(self) -> None:
        provider = OfflineReasoningProvider()

        response = provider.generate(
            ReasoningRequest(
                messages=[
                    ConversationMessage(role=MessageRole.USER, content="yo"),
                ]
            )
        )

        self.assertEqual(response.speech, "Hey. I am here. What are we working on?")

    def test_offline_reasoning_can_be_taught_word_meanings(self) -> None:
        provider = OfflineReasoningProvider()

        response = provider.generate(
            ReasoningRequest(
                messages=[
                    ConversationMessage(role=MessageRole.USER, content="yo means hello"),
                ]
            )
        )

        self.assertEqual(response.speech, 'Got it. I will treat "yo" as meaning hello.')

    def test_offline_reasoning_uses_taught_word_meanings_from_history(self) -> None:
        provider = OfflineReasoningProvider()

        response = provider.generate(
            ReasoningRequest(
                messages=[
                    ConversationMessage(role=MessageRole.USER, content="yo means hello"),
                    ConversationMessage(
                        role=MessageRole.ASSISTANT,
                        content='Got it. I will treat "yo" as meaning hello.',
                    ),
                    ConversationMessage(role=MessageRole.USER, content="do you know yo"),
                ]
            )
        )

        self.assertEqual(response.speech, 'Yes. In this conversation, "yo" means hello.')

    def test_offline_reasoning_explains_connector_need(self) -> None:
        provider = OfflineReasoningProvider()

        response = provider.generate(
            ReasoningRequest(
                messages=[
                    ConversationMessage(
                        role=MessageRole.USER,
                        content="what is on my calendar?",
                    ),
                ],
                likely_services=["calendar"],
            )
        )

        self.assertIn("connector.calendar", response.speech)

    def test_runtime_lists_connector_components(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(TerminalMessage(text="/connectors"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("connector.calendar", response.speech)
        self.assertIn("connector.files", response.speech)
        self.assertIn("connector.github", response.speech)
        self.assertIn("connector.notes", response.speech)
        self.assertIn("connector.web_search", response.speech)

    def test_runtime_shows_connector_component_detail(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(TerminalMessage(text="/connector github"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("Github Connector", response.speech)
        self.assertIn("list_issues", response.speech)
        self.assertIn("create_issue", response.speech)
        self.assertIn("approval required", response.speech)

    def test_unknown_connector_component_returns_confused_state(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(TerminalMessage(text="/connector slack"))

        self.assertEqual(response.face_state, FaceState.CONFUSED)
        self.assertIn("slack", response.speech)

    def test_runtime_runs_web_search_command_through_connector(self) -> None:
        registry = ServiceRegistry()
        connector = FakeSearchConnector()
        registry.register(connector)
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services={"web_search"},
        )

        response = runtime.respond(TerminalMessage(text="search Blob docs"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("I searched", response.speech)
        self.assertIn("Blob docs result", response.speech)
        self.assertIn("https://example.com/blob", response.speech)
        self.assertIsNotNone(connector.last_request)
        self.assertEqual(connector.last_request.action_name, "search_pages")
        self.assertEqual(connector.last_request.parameters["query"], "Blob docs")

    def test_runtime_uses_db_backed_connector_connection_status(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)

        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        connector_repository = ConnectorRepository(connection)

        registry = ServiceRegistry()
        connector = FakeSearchConnector()
        registry.register(connector)
        connector_repository.seed_from_registry(registry)
        connector_repository.create_connection(
            user_id="user-1",
            connector_name="web_search",
            status="connected",
        )
        runtime = AssistantRuntime(
            service_registry=registry,
            connector_repository=connector_repository,
            connector_user_id="user-1",
        )

        response = runtime.respond(TerminalMessage(text="search Blob docs"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("I searched", response.speech)
        self.assertIsNotNone(connector.last_request)

    def test_runtime_ignores_db_connector_rows_that_are_not_connected(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)

        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        connector_repository = ConnectorRepository(connection)

        registry = ServiceRegistry()
        connector = FakeSearchConnector()
        registry.register(connector)
        connector_repository.seed_from_registry(registry)
        connector_repository.create_connection(
            user_id="user-1",
            connector_name="web_search",
            status="not_connected",
        )
        runtime = AssistantRuntime(
            service_registry=registry,
            connector_repository=connector_repository,
            connector_user_id="user-1",
        )

        response = runtime.respond(TerminalMessage(text="search Blob docs"))

        self.assertEqual(response.face_state, FaceState.CONCERNED)
        self.assertIn("web_search is not connected", response.speech)
        self.assertIsNone(connector.last_request)

    def test_runtime_connects_and_disconnects_connector_with_stored_status(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)

        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        connector_repository = ConnectorRepository(connection)

        registry = ServiceRegistry()
        connector = FakeSearchConnector()
        registry.register(connector)
        connector_repository.seed_from_registry(registry)
        runtime = AssistantRuntime(
            service_registry=registry,
            connector_repository=connector_repository,
            connector_user_id="user-1",
        )

        status_before = runtime.respond(TerminalMessage(text="/connector status"))
        connected = runtime.respond(TerminalMessage(text="/connect connector web_search"))
        status_after_connect = runtime.respond(TerminalMessage(text="/connector status"))
        searched = runtime.respond(TerminalMessage(text="search Blob docs"))
        disconnected = runtime.respond(
            TerminalMessage(text="/disconnect connector web_search")
        )
        status_after_disconnect = runtime.respond(TerminalMessage(text="/connector status"))

        self.assertIn("web_search: not_connected", status_before.speech)
        self.assertEqual(connected.face_state, FaceState.DONE)
        self.assertIn("web_search is now connected", connected.speech)
        self.assertIn("web_search: connected", status_after_connect.speech)
        self.assertEqual(searched.face_state, FaceState.FOCUSED)
        self.assertEqual(disconnected.face_state, FaceState.DONE)
        self.assertIn("web_search is now disconnected", disconnected.speech)
        self.assertIn("web_search: not_connected", status_after_disconnect.speech)

    def test_runtime_does_not_connect_internal_connector(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(TerminalMessage(text="/connect connector notes"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("built in", response.speech)

    def test_runtime_search_command_reports_missing_query(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(TerminalMessage(text="search"))

        self.assertEqual(response.face_state, FaceState.CONFUSED)
        self.assertEqual(response.speech, "Search needs words.")

    def test_runtime_refuses_unconnected_external_connector_execution(self) -> None:
        registry = ServiceRegistry()
        connector = FakeSearchConnector()
        registry.register(connector)
        runtime = AssistantRuntime(service_registry=registry)

        response = runtime.respond(TerminalMessage(text="search Blob docs"))

        self.assertEqual(response.face_state, FaceState.CONCERNED)
        self.assertIn("web_search is not connected", response.speech)
        self.assertIn("click Connect", response.speech)
        self.assertIsNone(connector.last_request)

    def test_runtime_runs_notes_commands_through_connector(self) -> None:
        runtime = AssistantRuntime()

        created = runtime.respond(
            TerminalMessage(text="notes create roadmap: memory first, mobile second")
        )
        searched = runtime.respond(TerminalMessage(text="notes search roadmap"))
        appended = runtime.respond(
            TerminalMessage(text="notes append roadmap: calendar after notes")
        )
        listed = runtime.respond(TerminalMessage(text="notes"))

        self.assertEqual(created.face_state, FaceState.FOCUSED)
        self.assertIn('Created note "roadmap"', created.speech)
        self.assertIn("memory first", searched.speech)
        self.assertIn('Appended to note "roadmap"', appended.speech)
        self.assertIn("calendar after notes", listed.speech)

    def test_runtime_notes_command_reports_missing_input(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(TerminalMessage(text="notes create"))

        self.assertEqual(response.face_state, FaceState.CONFUSED)
        self.assertIn("notes.create needs", response.speech)

    def test_runtime_greenlights_connector_candidate(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(
            TerminalMessage(
                text=(
                    "connect app github docs=https://docs.github.com "
                    "category=code auth=oauth actions=list_issues,create_issue"
                )
            )
        )

        self.assertEqual(response.face_state, FaceState.DONE)
        self.assertIn("greenlit", response.speech)
        self.assertIn("approval required", response.speech)

    def test_runtime_saves_connector_candidate_as_global_definition(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        connector_repository = ConnectorRepository(connection)
        runtime = AssistantRuntime(
            connector_repository=connector_repository,
            connector_user_id="user-1",
        )

        response = runtime.respond(
            TerminalMessage(
                text=(
                    "connect app Google Calendar "
                    "docs=https://www.googleapis.com/discovery/v1/apis/calendar/v3/rest "
                    "category=calendar auth=oauth scopes=calendar.events "
                    "actions=events.list,events.insert"
                )
            )
        )

        definitions = connector_repository.list_definitions()
        self.assertEqual(response.face_state, FaceState.DONE)
        self.assertIn("Saved connector: google_calendar (accepted)", response.speech)
        self.assertEqual(len(definitions), 1)
        self.assertEqual(definitions[0].name, "google_calendar")
        self.assertEqual(definitions[0].status, "accepted")
        self.assertIn("connection documentation", definitions[0].status_message)
        self.assertEqual(
            [action.name for action in connector_repository.actions_for("google_calendar")],
            ["events.insert", "events.list"],
        )
        self.assertTrue(
            connector_repository.actions_for("google_calendar")[0].requires_approval
        )
        self.assertEqual(definitions[0].source_type, "openapi")
        self.assertEqual(
            definitions[0].source_locator,
            "https://www.googleapis.com/discovery/v1/apis/calendar/v3/rest",
        )
        self.assertEqual(definitions[0].verification_status, "passed")
        self.assertEqual(connector_repository.list_connections_for_user("user-1"), [])
        connection.close()

    def test_runtime_saves_mcp_candidate_as_global_catalog_entry(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        connector_repository = ConnectorRepository(connection)
        runtime = AssistantRuntime(
            connector_repository=connector_repository,
            connector_user_id="user-1",
        )

        response = runtime.respond(
            TerminalMessage(
                text=(
                    "connect mcp Playwright "
                    "docs=https://github.com/microsoft/playwright-mcp "
                    "transport=stdio command=npx auth=env "
                    "actions=browser_snapshot,browser_click"
                )
            )
        )
        catalog = runtime.respond(TerminalMessage(text="/connector catalog"))

        definitions = connector_repository.list_definitions()
        self.assertEqual(response.face_state, FaceState.DONE)
        self.assertIn("Saved connector: playwright (accepted)", response.speech)
        self.assertEqual(len(definitions), 1)
        self.assertEqual(definitions[0].name, "playwright")
        self.assertEqual(definitions[0].source_type, "mcp")
        self.assertEqual(definitions[0].source_locator, "npx")
        self.assertEqual(definitions[0].status, "accepted")
        self.assertIn("playwright: accepted; source=mcp", catalog.speech)
        self.assertIn("browser_snapshot", catalog.speech)
        self.assertIn("browser_click", catalog.speech)
        connection.close()

    def test_runtime_keeps_incomplete_mcp_candidate_pending(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(TerminalMessage(text="connect mcp playwright"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("needs_more_info", response.speech)
        self.assertIn("docs_url", response.speech)

    def test_runtime_discovers_stdio_mcp_tools_into_catalog(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        connector_repository = ConnectorRepository(connection)
        runtime = AssistantRuntime(
            connector_repository=connector_repository,
            connector_user_id="user-1",
        )

        try:
            with tempfile.TemporaryDirectory() as directory:
                server_path = Path(directory) / "fake_mcp.py"
                server_path.write_text(
                    """
import json
import sys

for line in sys.stdin:
    message = json.loads(line)
    method = message.get("method")
    if method == "initialize":
        response = {
            "jsonrpc": "2.0",
            "id": message["id"],
            "result": {
                "protocolVersion": "2025-11-25",
                "serverInfo": {"name": "fake-mcp", "version": "1.0.0"},
                "capabilities": {"tools": {}},
            },
        }
        print(json.dumps(response), flush=True)
    elif method == "tools/list":
        response = {
            "jsonrpc": "2.0",
            "id": message["id"],
            "result": {
                "tools": [
                    {
                        "name": "search_notes",
                        "description": "Search notes.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {"query": {"type": "string"}},
                        },
                    },
                    {
                        "name": "create_note",
                        "description": "Create a note.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {"title": {"type": "string"}},
                        },
                    },
                ]
            },
        }
        print(json.dumps(response), flush=True)
""".lstrip()
                )
                command = f"{sys.executable} {server_path}"

                response = runtime.respond(
                    TerminalMessage(
                        text=(
                            "discover mcp LocalNotes "
                            "docs=https://github.com/blob/localnotes-mcp "
                            f"command=\"{command}\""
                        )
                    )
                )
                catalog = runtime.respond(TerminalMessage(text="/connector catalog"))

            definitions = connector_repository.list_definitions()
            actions = connector_repository.actions_for("localnotes")
            create_action = next(action for action in actions if action.name == "create_note")
            search_action = next(action for action in actions if action.name == "search_notes")

            self.assertEqual(response.face_state, FaceState.DONE)
            self.assertIn("fake-mcp 1.0.0", response.speech)
            self.assertIn("Saved connector: localnotes (accepted)", response.speech)
            self.assertEqual(definitions[0].source_type, "mcp")
            self.assertEqual(definitions[0].source_locator, command)
            self.assertEqual(create_action.risk_level, "write")
            self.assertTrue(create_action.requires_approval)
            self.assertEqual(create_action.policy_status, "allowed")
            self.assertEqual(create_action.approval_mode, "per_call")
            self.assertIn('"title"', create_action.input_schema_json)
            self.assertEqual(search_action.risk_level, "read")
            self.assertFalse(search_action.requires_approval)
            self.assertEqual(search_action.policy_status, "allowed")
            self.assertEqual(search_action.approval_mode, "none")
            self.assertIn("create_note(write, allowed, per_call, schema)", catalog.speech)
            self.assertIn("search_notes(read, allowed, none, schema)", catalog.speech)
        finally:
            connection.close()

    def test_runtime_routes_discovered_mcp_tool_calls_through_executor(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        connector_repository = ConnectorRepository(connection)
        runtime = AssistantRuntime(
            connector_repository=connector_repository,
            connector_user_id="user-1",
        )

        try:
            with tempfile.TemporaryDirectory() as directory:
                server_path = Path(directory) / "fake_mcp.py"
                server_path.write_text(
                    """
import json
import sys

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    message = json.loads(line)
    method = message.get("method")
    if method == "initialize":
        response = {
            "jsonrpc": "2.0",
            "id": message["id"],
            "result": {
                "protocolVersion": "2025-11-25",
                "serverInfo": {"name": "fake-mcp", "version": "1.0.0"},
                "capabilities": {"tools": {}},
            },
        }
        print(json.dumps(response), flush=True)
    elif method == "tools/list":
        response = {
            "jsonrpc": "2.0",
            "id": message["id"],
            "result": {
                "tools": [
                    {
                        "name": "search_notes",
                        "description": "Search notes.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {"query": {"type": "string"}},
                        },
                    },
                    {
                        "name": "create_note",
                        "description": "Create a note.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {"title": {"type": "string"}},
                        },
                    },
                ]
            },
        }
        print(json.dumps(response), flush=True)
    elif method == "tools/call":
        params = message.get("params", {})
        tool_name = params.get("name")
        arguments = params.get("arguments", {})
        if tool_name == "search_notes":
            result = {
                "content": [
                    {"type": "text", "text": "found: " + str(arguments.get("query"))}
                ]
            }
        elif tool_name == "create_note":
            result = {
                "content": [
                    {"type": "text", "text": "created: " + str(arguments.get("title"))}
                ]
            }
        else:
            result = {"content": [], "isError": True}
        response = {
            "jsonrpc": "2.0",
            "id": message["id"],
            "result": result,
        }
        print(json.dumps(response), flush=True)
""".lstrip()
                )
                command = f"{sys.executable} {server_path}"

                discovery_response = runtime.respond(
                    TerminalMessage(
                        text=(
                            "discover mcp LocalNotes "
                            "docs=https://github.com/blob/localnotes-mcp "
                            f'command="{command}"'
                        )
                    )
                )
                self.assertEqual(discovery_response.face_state, FaceState.DONE)

                connect_response = runtime.respond(
                    TerminalMessage(text="/connect connector localnotes")
                )
                self.assertEqual(connect_response.face_state, FaceState.DONE)

                read_execution = runtime.execute_connector(
                    ServiceRequest(
                        service_name="localnotes",
                        action_name="search_notes",
                        parameters={"query": "todo"},
                    )
                )
                pending_write = runtime.execute_connector(
                    ServiceRequest(
                        service_name="localnotes",
                        action_name="create_note",
                        parameters={"title": "Groceries"},
                    )
                )
                approved_write = runtime.execute_connector(
                    ServiceRequest(
                        service_name="localnotes",
                        action_name="create_note",
                        parameters={"title": "Groceries"},
                        approved=True,
                    )
                )

            self.assertTrue(read_execution.decision.allowed)
            assert read_execution.result is not None
            self.assertEqual(read_execution.result.summary, "found: todo")
            self.assertEqual(read_execution.result.data["mcp_connector"], "localnotes")
            self.assertEqual(read_execution.result.data["mcp_server"], "fake-mcp")
            self.assertEqual(read_execution.result.data["mcp_tool"], "search_notes")

            self.assertFalse(pending_write.decision.allowed)
            self.assertIsNone(pending_write.result)
            self.assertIsNotNone(pending_write.approval_request)

            self.assertTrue(approved_write.decision.allowed)
            assert approved_write.result is not None
            self.assertEqual(approved_write.result.summary, "created: Groceries")

            activity_summaries = [event.summary for event in runtime.activity_events]
            self.assertIn("found: todo", activity_summaries)
            self.assertIn("created: Groceries", activity_summaries)
        finally:
            connection.close()

    def test_runtime_dedupes_repeated_connector_candidate_requests_globally(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        connector_repository = ConnectorRepository(connection)
        runtime = AssistantRuntime(
            connector_repository=connector_repository,
            connector_user_id="user-1",
        )
        command = (
            "connect app github docs=https://docs.github.com "
            "category=code auth=oauth actions=list_issues"
        )

        first = runtime.respond(TerminalMessage(text=command))
        second = runtime.respond(TerminalMessage(text=command))

        definitions = connector_repository.list_definitions()
        self.assertIn("Saved connector:", first.speech)
        self.assertIn("Saved connector:", second.speech)
        self.assertEqual(len(definitions), 1)
        self.assertEqual(definitions[0].name, "github")
        self.assertEqual(definitions[0].status, "accepted")
        connection.close()

    def test_runtime_blocks_money_connector_candidate(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(
            TerminalMessage(
                text=(
                    "connect app stripe docs=https://docs.stripe.com "
                    "category=billing auth=oauth actions=create_refund"
                )
            )
        )

        self.assertEqual(response.face_state, FaceState.CONCERNED)
        self.assertIn("blocked", response.speech)
        self.assertIn("Level 5", response.speech)

    def test_runtime_saves_blocked_connector_candidate_as_rejected(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        connector_repository = ConnectorRepository(connection)
        runtime = AssistantRuntime(
            connector_repository=connector_repository,
            connector_user_id="user-1",
        )

        response = runtime.respond(
            TerminalMessage(
                text=(
                    "connect app stripe docs=https://docs.stripe.com "
                    "category=billing auth=oauth actions=create_refund"
                )
            )
        )

        definitions = connector_repository.list_definitions()
        self.assertEqual(response.face_state, FaceState.CONCERNED)
        self.assertEqual(len(definitions), 1)
        self.assertEqual(definitions[0].name, "stripe")
        self.assertEqual(definitions[0].status, "rejected")
        self.assertIn("money", definitions[0].status_message)
        self.assertEqual(definitions[0].verification_status, "failed")
        connection.close()

    def test_runtime_calendar_write_creates_pending_approval(self) -> None:
        registry = ServiceRegistry()
        connector = FakeCalendarConnector()
        registry.register(connector)
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services={"calendar"},
        )

        response = runtime.respond(
            TerminalMessage(
                text=(
                    "calendar add Planning from "
                    "2026-06-24T12:00:00+02:00 to 2026-06-24T12:30:00+02:00"
                )
            )
        )

        self.assertEqual(response.face_state, FaceState.WAITING_FOR_APPROVAL)
        self.assertIn("Approval needed", response.speech)
        self.assertIn("/approve", response.speech)
        self.assertEqual(len(runtime.pending_approvals), 1)
        self.assertIsNone(connector.last_request)

    def test_runtime_approval_runs_stored_calendar_request(self) -> None:
        registry = ServiceRegistry()
        connector = FakeCalendarConnector()
        registry.register(connector)
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services={"calendar"},
        )

        response = runtime.respond(
            TerminalMessage(
                text=(
                    "calendar add Planning from "
                    "2026-06-24T12:00:00+02:00 to 2026-06-24T12:30:00+02:00"
                )
            )
        )
        approval_id = next(iter(runtime.pending_approvals))
        approved = runtime.respond(TerminalMessage(text=f"/approve {approval_id}"))
        activity = runtime.respond(TerminalMessage(text="/activity"))

        self.assertIn("calendar event", approved.speech)
        self.assertIsNotNone(connector.last_request)
        self.assertTrue(connector.last_request.approved)
        self.assertIn("calendar.create_event", activity.speech)
        self.assertIn("success", activity.speech)


class FakeConnector:
    def __init__(self, name: str, actions: tuple[ServiceAction, ...]) -> None:
        self.name = name
        self.actions = actions

    def run(self, request):  # type: ignore[no-untyped-def]
        raise NotImplementedError


class FakeSearchConnector:
    name = "web_search"
    actions = (
        ServiceAction(
            name="search_pages",
            description="Search public web pages.",
        ),
    )

    def __init__(self) -> None:
        self.last_request: ServiceRequest | None = None

    def run(self, request: ServiceRequest) -> ServiceResult:
        self.last_request = request
        return ServiceResult(
            summary='web_search returned 1 result(s) for "Blob docs".',
            data={
                "configured": True,
                "provider": "fake",
                "query": request.parameters["query"],
                "results": [
                    {
                        "title": "Blob docs result",
                        "url": "https://example.com/blob",
                        "snippet": "A tiny result.",
                        "source": "Example",
                    }
                ],
            },
        )


class FakeCalendarConnector:
    name = "calendar"
    actions = (
        ServiceAction(
            name="list_events",
            description="List events.",
        ),
        ServiceAction(
            name="create_event",
            description="Create event.",
            requires_approval=True,
        ),
    )

    def __init__(self) -> None:
        self.last_request: ServiceRequest | None = None

    def run(self, request: ServiceRequest) -> ServiceResult:
        self.last_request = request
        return ServiceResult(
            summary='calendar event "Planning" saved.',
            data={
                "event": {
                    "id": "event-1",
                    "summary": request.parameters["summary"],
                }
            },
        )


if __name__ == "__main__":
    unittest.main()
