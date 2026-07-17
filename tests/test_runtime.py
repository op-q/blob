import unittest
import json
import os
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
from server.assistant_api.runtime import (
    AssistantRuntime,
    auth_type_for_runtime_connector,
    connector_key_url,
    connector_label,
    freshen_repeated_speech,
    parse_project_command,
    time_context_lines,
)
from server.assistant_api.session import FaceState, TerminalMessage
from server.connectors.services import (
    ServiceAction,
    ServiceActivityEvent,
    ServiceRegistry,
    ServiceRequest,
    ServiceResult,
)
from server.storage import (
    AutopilotActivityRepository,
    AutopilotPermissionRepository,
    ConnectorRepository,
    MemoryRepository,
    ProjectNoteRepository,
    ProjectRepository,
    QueuedTaskRepository,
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
        self.assertEqual(response.response_source, "model:fixed")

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
        self.assertIn("fresh wording", listed.content or "")

    def test_runtime_temporal_memory_is_explicitly_not_a_reminder(self) -> None:
        runtime = AssistantRuntime()

        stored = runtime.respond(
            TerminalMessage(text="remember note: my meeting at 2 tomorrow")
        )

        self.assertIn("Stored note", stored.speech)
        self.assertIn("not a scheduled reminder", stored.speech)

    def test_runtime_list_notes_routes_to_notes_connector(self) -> None:
        runtime = AssistantRuntime()
        runtime.respond(TerminalMessage(text="remember note: my meeting at 2 tomorrow"))

        listed = runtime.respond(TerminalMessage(text="list notes"))

        self.assertEqual(listed.caption, "Notes")
        self.assertEqual(listed.response_source, "server")
        self.assertIn("meeting at 2 tomorrow", listed.content or listed.speech)

        repeated = runtime.respond(TerminalMessage(text="i told you to list my notes"))
        self.assertEqual(repeated.caption, "Notes")
        self.assertEqual(repeated.response_source, "server")
        self.assertIn("meeting at 2 tomorrow", repeated.content or repeated.speech)

    def test_activity_command_reads_persistent_autopilot_log(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        repository = AutopilotActivityRepository(connection)
        repository.create(
            user_id="user-1",
            task="Persist activity.",
            reason="Needed for away summary.",
            files_changed="server/storage/database.py",
            checks_run="unittest: OK",
            review_result="No findings.",
            commit_hash="abc1234",
            next_planned_task="Choose backlog task.",
        )
        runtime = AssistantRuntime(
            autopilot_activity_repository=repository,
            autopilot_activity_user_id="user-1",
        )

        response = runtime.respond(TerminalMessage(text="/activity"))

        self.assertIn("Autopilot activity", response.speech)
        self.assertIn("Persist activity.", response.speech)
        self.assertIn("server/storage/database.py", response.speech)
        self.assertIn("abc1234", response.speech)
        connection.close()

    def test_autopilot_permissions_are_stored_checked_and_revoked(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        UserRepository(connection).upsert(UserRecord(id="owner-1", display_name="O"))
        repository = AutopilotPermissionRepository(connection)
        runtime = AssistantRuntime(
            autopilot_permission_repository=repository,
            autopilot_permission_user_id="owner-1",
        )

        denied = runtime.respond(TerminalMessage(text="/autopilot can push"))
        non_owner_grant = runtime.respond(TerminalMessage(text="/autopilot grant push"))

        previous_owner = os.environ.get("BLOB_AUTOPILOT_OWNER_USER_ID")
        os.environ["BLOB_AUTOPILOT_OWNER_USER_ID"] = "owner-1"
        try:
            granted = runtime.respond(TerminalMessage(text="/autopilot grant push"))
            allowed = runtime.respond(TerminalMessage(text="/autopilot can push"))
            other_action = runtime.respond(
                TerminalMessage(text="/autopilot can open_draft_pr")
            )
            revoked = runtime.respond(TerminalMessage(text="/autopilot revoke push"))
            denied_again = runtime.respond(TerminalMessage(text="/autopilot can push"))
        finally:
            if previous_owner is None:
                os.environ.pop("BLOB_AUTOPILOT_OWNER_USER_ID", None)
            else:
                os.environ["BLOB_AUTOPILOT_OWNER_USER_ID"] = previous_owner

        self.assertIn("may not push", denied.speech)
        self.assertIn("Only the configured owner", non_owner_grant.speech)
        self.assertIn("Standing permission recorded: push", granted.speech)
        self.assertIn("may push", allowed.speech)
        self.assertIn("may not open_draft_pr", other_action.speech)
        self.assertIn("Standing permission revoked: push", revoked.speech)
        self.assertIn("may not push", denied_again.speech)
        connection.close()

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

    def test_runtime_keeps_single_global_user_profile_memory(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Ready."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        initial_profiles = [
            item
            for item in runtime.memory_book.items
            if item.kind.value == "profile"
        ]
        self.assertEqual(len(initial_profiles), 1)

        runtime.respond(
            TerminalMessage(text="remember profile: User is building Blob.")
        )
        runtime.respond(
            TerminalMessage(text="remember profile: User prefers mobile-first demos.")
        )
        runtime.respond(TerminalMessage(text="why is this hard?"))

        profiles = [
            item
            for item in runtime.memory_book.items
            if item.kind.value == "profile"
        ]
        self.assertEqual(len(profiles), 1)
        self.assertIn("mobile-first demos", profiles[0].content)
        self.assertNotIn("building Blob", profiles[0].content)
        self.assertIsNotNone(provider.last_request)
        system_prompt = provider.last_request.messages[0].content
        self.assertIn("Server global user profile memory:", system_prompt)
        self.assertIn("User prefers mobile-first demos", system_prompt)

    def test_runtime_searches_and_forgets_memory(self) -> None:
        runtime = AssistantRuntime()
        runtime.respond(
            TerminalMessage(text="remember preference: User likes fresh wording.")
        )

        searched = runtime.respond(TerminalMessage(text="memory search wording"))
        forgotten = runtime.respond(TerminalMessage(text="forget memory wording"))
        listed = runtime.respond(TerminalMessage(text="memory"))

        self.assertIn("fresh wording", searched.content or "")
        self.assertIn("Archived 1 memory item", forgotten.speech)
        self.assertNotIn("fresh wording", listed.content or "")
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

        self.assertIn("fresh wording", listed.content or "")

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

            self.assertIn(
                "Current task: Build the operator loop.", started.content or ""
            )
            self.assertIn("Logged: Created storage.", logged.speech)
            self.assertIn("server task capsule", status.content or "")
            self.assertIn("add tests", status.content or "")
            self.assertIn("Created storage.", status.content or "")
            self.assertIn(
                "Objective:\nBuild the operator loop.", packet.content or ""
            )
            self.assertIn("Approval required:", packet.content or "")
            self.assertIn(
                "docs/saves/current-handoff.md", packet.content or ""
            )
            self.assertIn("Agent target: Codex", codex_packet.content or "")
            self.assertIn("Agent target: Claude", claude_packet.content or "")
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
            self.assertIn("task.current [task]", components.content or "")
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

        self.assertEqual(response.speech, "Hey. Den light on.")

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

    def test_runtime_suppresses_connector_name_drop_in_casual_conversation(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(
                speech="I can help with GitHub, Codex, Calendar, and connectors."
            )
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="hey how are you"))

        lowered = response.speech.lower()
        self.assertNotIn("github", lowered)
        self.assertNotIn("codex", lowered)
        self.assertNotIn("calendar", lowered)
        self.assertNotIn("connector", lowered)
        self.assertIn("right part", response.speech)

    def test_runtime_allows_connector_names_for_coding_tool_advice(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="For coding, GitHub and Codex fit this.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(text="which connector should I use for coding?")
        )

        self.assertIn("GitHub", response.speech)
        self.assertIn("Codex", response.speech)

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

    def test_idle_nudge_is_proactive_and_uses_model_context(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="Still here. Tiny den light on.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)
        runtime.respond(TerminalMessage(text="help me plan ponchii"))

        response = runtime.respond_to_idle_nudge()

        self.assertEqual(response.face_state, FaceState.LISTENING)
        self.assertEqual(response.speech, "Still here. Tiny den light on.")
        self.assertEqual(response.response_source, "proactive-model:fixed")
        self.assertIn("Proactive Idle Nudge", provider.last_request.messages[0].content)
        self.assertIn("mutual partner conversation", provider.last_request.messages[0].content)
        self.assertTrue(
            any(
                message.content == "help me plan ponchii"
                for message in provider.last_request.messages
            )
        )

    def test_idle_nudge_fallback_is_not_needy(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="What's on your mind?")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond_to_idle_nudge()

        self.assertTrue(response.speech)
        self.assertNotIn("why", response.speech.lower())
        self.assertNotIn("not responding", response.speech.lower())

    def test_idle_nudge_hides_dev_model_failure_text(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(
                speech="[brain unavailable — unusable output 'empty']"
            )
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond_to_idle_nudge()

        self.assertNotIn("brain unavailable", response.speech)
        self.assertNotIn("unusable output", response.speech)

    def test_runtime_handles_laughter_simply(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Small laugh accepted."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="xD"))

        self.assertEqual(response.speech, "Small laugh accepted.")
        self.assertIsNotNone(provider.last_request)

    def test_runtime_handles_response_praise(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="Marked. That shape works.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="well that is a good response"))

        self.assertEqual(response.speech, "Marked. That shape works.")
        self.assertIsNotNone(provider.last_request)

    def test_runtime_answers_capability_question_as_work_operator(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="I'm an assistant of sorts.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(text="i was just curious what you do")
        )

        self.assertIn("collection", response.speech)
        self.assertIn("wired in", response.speech)
        self.assertIn("codex", (response.content or "").lower())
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

        self.assertIn("projects and tasks", response.speech)
        self.assertIn("codex", (response.content or "").lower())
        self.assertNotIn("What kind of work", response.speech)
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

    def test_runtime_capability_answer_names_current_working_surfaces(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="I can do anything."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="what can you do"))

        self.assertEqual(response.caption, "Capabilities")
        self.assertIn("memory", response.speech)
        self.assertIn("notes", response.speech)
        self.assertIn("wired in", response.speech)
        self.assertIn("codex", (response.content or "").lower())
        self.assertIsNone(provider.last_request)

    def test_conversational_input_is_model_first_not_canned_reflex(self) -> None:
        # After the model-first flip, conversational turns that used to be canned
        # reflexes (welp, bored, apology, agenda, friend, "what's going on") must
        # reach the reasoning model instead of returning a hardcoded string.
        conversational = [
            "welp",
            "i'm so bored",
            "sorry about that",
            "whats the agenda today",
            "you are a good friend",
            "whats going on",
            "give me a suggestion on what to do in codex",
        ]
        for text in conversational:
            provider = FixedReasoningProvider(
                ReasoningResponse(speech="Fresh model line.")
            )
            runtime = AssistantRuntime(reasoning_provider=provider)
            runtime.respond(TerminalMessage(text=text))
            self.assertIsNotNone(
                provider.last_request,
                msg=f"expected {text!r} to reach the model, not a canned reflex",
            )

    def test_truthfulness_reflexes_still_intercept_before_model(self) -> None:
        # The kept guards must NOT defer to the model: capability and wrapper
        # answers stay server-owned so Blob cannot over-claim or be talked into
        # calling itself a fine wrapper.
        for text in ("what can you do", "is blob just a wrapper"):
            provider = FixedReasoningProvider(
                ReasoningResponse(speech="model would say something else")
            )
            runtime = AssistantRuntime(reasoning_provider=provider)
            runtime.respond(TerminalMessage(text=text))
            self.assertIsNone(
                provider.last_request,
                msg=f"expected {text!r} to be a server-owned truthfulness reflex",
            )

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

    def test_runtime_handles_awake_blob_ping(self) -> None:
        provider = SequenceReasoningProvider(("Tiny blink.", "Still me."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        first = runtime.respond(TerminalMessage(text="blob"))
        second = runtime.respond(TerminalMessage(text="blob"))

        self.assertEqual(first.speech, "Tiny blink.")
        self.assertEqual(second.speech, "Still me.")
        self.assertEqual(len(provider.requests), 2)

    def test_runtime_falls_back_when_directed_reply_is_generic_llm_voice(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="What's on your mind?")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="hey"))

        self.assertEqual(response.speech, "Hey. Den light on.")
        self.assertIsNotNone(provider.last_request)
        self.assertIn(
            "Directed Conversation Reflex",
            provider.last_request.messages[0].content,
        )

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
            (
                "Correction. That model reply did not create a routine or scheduled job. "
                "No persisted schedule result exists for it."
            ),
        )
        self.assertIsNotNone(provider.last_request)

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
        self.assertIn("calendar", response.content or "")
        self.assertIn("files", response.content or "")
        self.assertIn("github", response.content or "")
        self.assertIn("notes", response.content or "")
        self.assertIn("web search", response.content or "")
        self.assertIsNotNone(response.blocks)
        self.assertEqual(response.blocks[0]["type"], "choice_list")

    def test_runtime_shows_connector_component_detail(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(TerminalMessage(text="/connector github"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("Github Connector", response.speech)
        self.assertIn("read_repo", response.speech)
        self.assertIn("open_pr", response.speech)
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

    def test_runtime_runs_codex_command_through_connector(self) -> None:
        registry = ServiceRegistry()
        connector = FakeCodexConnector()
        registry.register(connector)
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services={"codex_cloud"},
        )

        response = runtime.respond(TerminalMessage(text="/codex how do I memoize"))

        self.assertIsNotNone(connector.last_request)
        self.assertEqual(connector.last_request.action_name, "ask_code")
        self.assertEqual(connector.last_request.parameters["prompt"], "how do I memoize")
        self.assertIn("Use useCallback to memoize.", response.content)
        self.assertEqual(response.caption, "Codex")

    def test_runtime_codex_task_requires_approval_then_runs(self) -> None:
        registry = ServiceRegistry()
        connector = FakeCodexConnector()
        registry.register(connector)
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services={"codex_cloud"},
        )

        pending = runtime.respond(TerminalMessage(text="/codex task add dark mode"))

        self.assertEqual(len(runtime.pending_approvals), 1)
        approval_id = next(iter(runtime.pending_approvals))
        approved = runtime.respond(TerminalMessage(text=f"/approve {approval_id}"))

        self.assertIsNotNone(pending.speech)
        self.assertEqual(connector.last_request.action_name, "submit_task")
        self.assertEqual(connector.last_request.parameters["task"], "add dark mode")
        self.assertTrue(connector.last_request.approved)
        self.assertIn("Use useCallback to memoize.", approved.content)

    def test_connecting_codex_does_not_replace_reasoning_brain(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)
        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        connector_repository = ConnectorRepository(connection)
        registry = ServiceRegistry()
        registry.register(FakeCodexConnector())
        connector_repository.seed_from_registry(registry)

        provider = FixedReasoningProvider(ReasoningResponse(speech="Ollama brain."))
        runtime = AssistantRuntime(
            reasoning_provider=provider,
            service_registry=registry,
            connector_repository=connector_repository,
            connector_user_id="user-1",
        )

        runtime.respond_to_connector_connection_change(
            "codex_cloud", status="connected", raw_credential="sk-x"
        )

        # The brain must still be the original provider, not swapped to OpenAI.
        self.assertIs(runtime.reasoning_provider, provider)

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
        self.assertIn("web search is not connected yet", response.speech)
        self.assertNotIn("web_search", response.speech)
        self.assertEqual(response.needs_connect, "web_search")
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

        self.assertIn("web search: not_connected", status_before.content)
        self.assertEqual(connected.face_state, FaceState.DONE)
        self.assertIn("web_search is now connected", connected.speech)
        self.assertIn("web search: connected", status_after_connect.content)
        self.assertEqual(searched.face_state, FaceState.FOCUSED)
        self.assertEqual(disconnected.face_state, FaceState.DONE)
        self.assertIn("web_search is now disconnected", disconnected.speech)
        self.assertIn("web search: not_connected", status_after_disconnect.content)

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
        self.assertIn("web search is not connected yet", response.speech)
        self.assertNotIn("web_search", response.speech)
        self.assertIn("connector prompt", response.speech)
        self.assertEqual(response.needs_connect, "web_search")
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
        self.assertIn("memory first", searched.content or "")
        self.assertIn('Appended to note "roadmap"', appended.speech)
        self.assertIn("calendar after notes", listed.content or "")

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
        self.assertIn("Saved connector: google_calendar (pending_review)", response.speech)
        self.assertEqual(len(definitions), 1)
        self.assertEqual(definitions[0].name, "google_calendar")
        self.assertEqual(definitions[0].status, "pending_review")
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
        self.assertNotIn("pending_review", response.speech)
        self.assertIn(
            "Saved connector: playwright (pending_review)",
            response.content,
        )
        self.assertEqual(len(definitions), 1)
        self.assertEqual(definitions[0].name, "playwright")
        self.assertEqual(definitions[0].source_type, "mcp")
        self.assertEqual(definitions[0].source_locator, "npx")
        self.assertEqual(definitions[0].status, "pending_review")
        self.assertIn("playwright: pending_review; source=mcp", catalog.content)
        self.assertIn("browser_snapshot", catalog.content)
        self.assertIn("browser_click", catalog.content)
        connection.close()

    def test_runtime_keeps_incomplete_mcp_candidate_pending(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(TerminalMessage(text="connect mcp playwright"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertNotIn("needs_more_info", response.speech)
        self.assertIn("needs_more_info", response.content)
        self.assertIn("docs_url", response.content)

    def test_bare_connect_mcp_summons_client_card(self) -> None:
        runtime = AssistantRuntime()

        for phrase in ("connect mcp", "add an MCP server", "add mcp server"):
            response = runtime.respond(TerminalMessage(text=phrase))
            self.assertEqual(response.needs_connect, "mcp", phrase)
            self.assertEqual(response.face_state, FaceState.FOCUSED, phrase)
            self.assertEqual(response.response_source, "server", phrase)
            self.assertNotIn("needs_more_info", response.speech, phrase)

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
            self.assertIn("Saved connector: localnotes (pending_review)", response.speech)
            self.assertEqual(definitions[0].status, "pending_review")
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
            self.assertIn("create_note(write, allowed, per_call, schema)", catalog.content)
            self.assertIn("search_notes(read, allowed, none, schema)", catalog.content)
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
                self.assertIn("pending_review", discovery_response.speech)

                blocked_connect = runtime.respond(
                    TerminalMessage(text="/connect connector localnotes")
                )
                self.assertEqual(blocked_connect.face_state, FaceState.CONFUSED)
                self.assertIn("No connector named", blocked_connect.speech)

                non_operator_review = runtime.respond(
                    TerminalMessage(text="/connector approve localnotes")
                )
                self.assertEqual(non_operator_review.face_state, FaceState.CONCERNED)
                self.assertIn("operator-only", non_operator_review.speech)

                previous_operator = os.environ.get("BLOB_CONNECTOR_OPERATOR_USER_ID")
                os.environ["BLOB_CONNECTOR_OPERATOR_USER_ID"] = "user-1"
                try:
                    review_response = runtime.respond(
                        TerminalMessage(text="/connector approve localnotes")
                    )
                finally:
                    if previous_operator is None:
                        os.environ.pop("BLOB_CONNECTOR_OPERATOR_USER_ID", None)
                    else:
                        os.environ["BLOB_CONNECTOR_OPERATOR_USER_ID"] = previous_operator
                self.assertEqual(review_response.face_state, FaceState.DONE)
                self.assertIn("localnotes is accepted", review_response.speech)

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
        self.assertEqual(definitions[0].status, "pending_review")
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


class FakeCodexConnector:
    name = "codex_cloud"
    actions = (
        ServiceAction(name="ask_code", description="Ask Codex a coding question."),
        ServiceAction(
            name="submit_task",
            description="Submit a coding task.",
            requires_approval=True,
        ),
    )

    def __init__(self) -> None:
        self.last_request: ServiceRequest | None = None

    def run(self, request: ServiceRequest) -> ServiceResult:
        self.last_request = request
        return ServiceResult(
            summary="Use useCallback.",
            data={"answer": "Use useCallback to memoize.", "model": "codex-mini-latest"},
        )


class TimeGroundingTests(unittest.TestCase):
    def test_time_context_lines_carry_the_real_clock(self) -> None:
        from datetime import datetime

        lines = time_context_lines(datetime(2026, 7, 2, 14, 5))

        self.assertIn("2026-07-02", lines[0])
        self.assertIn("14:05", lines[0])
        self.assertIn("Never invent", lines[1])

    def test_model_prompt_is_grounded_with_the_server_clock(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="It is now."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        runtime.respond(TerminalMessage(text="what time is it right now?"))

        self.assertIsNotNone(provider.last_request)
        system_prompt = provider.last_request.messages[0].content
        self.assertIn("Current date and time from the server clock", system_prompt)

    def test_reminder_ask_is_truthful_when_schedule_storage_is_unavailable(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="Sure, scheduled!")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(
            TerminalMessage(text="remind me to take out the trash at 6pm")
        )

        self.assertIn("Schedule storage is not attached", response.speech)
        self.assertIn("Nothing was saved", response.speech)
        self.assertNotIn("Nice little machine", response.speech)
        self.assertIsNone(provider.last_request)


class ConnectorStatusMetadataTests(unittest.TestCase):
    def test_auth_types_match_real_connect_paths(self) -> None:
        self.assertEqual(auth_type_for_runtime_connector("codex_cloud"), "api_key")
        self.assertEqual(auth_type_for_runtime_connector("github"), "api_key")
        self.assertEqual(auth_type_for_runtime_connector("web_search"), "api_key")
        self.assertEqual(auth_type_for_runtime_connector("calendar"), "oauth")
        self.assertEqual(auth_type_for_runtime_connector("notes"), "manual")
        self.assertEqual(auth_type_for_runtime_connector("elevenlabs"), "manual")
        self.assertEqual(auth_type_for_runtime_connector("unknown_thing"), "manual")

    def test_connector_labels_are_card_titles(self) -> None:
        self.assertEqual(connector_label("codex_cloud"), "Codex")
        self.assertEqual(connector_label("github"), "GitHub")
        self.assertEqual(connector_label("web_search"), "Web Search")
        self.assertEqual(connector_label("calendar"), "Calendar")
        self.assertEqual(connector_label("some_new_service"), "Some New Service")

    def test_key_urls_only_for_api_key_connectors(self) -> None:
        self.assertTrue(connector_key_url("codex_cloud").startswith("https://"))
        self.assertTrue(connector_key_url("github").startswith("https://"))
        self.assertIsNone(connector_key_url("calendar"))
        self.assertIsNone(connector_key_url("notes"))
        self.assertIsNone(connector_key_url("unknown_thing"))

    def test_connector_statuses_rows_carry_label_and_auth_metadata(self) -> None:
        runtime = AssistantRuntime()

        rows = {str(row["name"]): row for row in runtime.connector_statuses()}

        for row in rows.values():
            self.assertIn("label", row)
            self.assertIn("auth_type", row)
        self.assertEqual(rows["codex_cloud"]["label"], "Codex")
        self.assertEqual(rows["codex_cloud"]["auth_type"], "api_key")
        self.assertEqual(rows["codex_cloud"]["key_url"], "https://platform.openai.com/api-keys")
        self.assertEqual(rows["github"]["label"], "GitHub")
        self.assertEqual(rows["github"]["auth_type"], "api_key")
        self.assertEqual(rows["github"]["key_url"], "https://github.com/settings/tokens")
        self.assertEqual(rows["calendar"]["auth_type"], "oauth")
        self.assertNotIn("key_url", rows["calendar"])
        self.assertNotIn("key_url", rows["notes"])


class ShownContentHistoryTests(unittest.TestCase):
    def test_model_sees_listed_projects_in_history(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)
        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        provider = FixedReasoningProvider(ReasoningResponse(speech="Noted."))
        runtime = AssistantRuntime(
            reasoning_provider=provider,
            project_repository=ProjectRepository(connection),
            project_user_id="user-1",
            user_repository=UserRepository(connection),
        )

        runtime.respond(TerminalMessage(text="create project alpha"))
        runtime.respond(TerminalMessage(text="list my projects"))
        runtime.respond(TerminalMessage(text="why should we do this?"))

        self.assertIsNotNone(provider.last_request)
        history_text = "\n".join(
            message.content for message in provider.last_request.messages
        )
        self.assertIn("[Shown to user]", history_text)
        self.assertIn("Projects (1):", history_text)
        self.assertIn("alpha", history_text)


class ConnectorChoiceListTests(unittest.TestCase):
    def test_connectors_word_returns_numbered_pickable_list(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(TerminalMessage(text="connectors"))

        self.assertIn("1.", response.content or "")
        self.assertNotIn("1.", response.speech)
        self.assertIsNotNone(response.blocks)
        self.assertEqual(response.blocks[0]["type"], "choice_list")
        self.assertIsNotNone(runtime.pending_choice)

    def test_number_answer_picks_the_listed_connector(self) -> None:
        runtime = AssistantRuntime()
        listing = runtime.respond(TerminalMessage(text="connectors"))
        second_label = runtime.pending_choice.options[1].label

        picked = runtime.respond(TerminalMessage(text="2"))

        self.assertIn("Codex", second_label)
        self.assertIn("Codex", (picked.speech or "") + (picked.content or ""))
        self.assertIsNone(runtime.pending_choice)
        self.assertIn("2. Codex", listing.content or "")

    def test_unrelated_answer_drops_the_choice_and_routes_normally(self) -> None:
        runtime = AssistantRuntime()
        runtime.respond(TerminalMessage(text="connectors"))

        response = runtime.respond(TerminalMessage(text="/status"))

        self.assertIsNone(runtime.pending_choice)
        self.assertNotIn("Codex", response.speech)


class CasualNameDropGuardTests(unittest.TestCase):
    def test_everyday_service_words_are_not_name_drops(self) -> None:
        from server.assistant_api.runtime import mentions_known_connector_or_service

        names = ["notes", "files", "weather", "calendar", "web_search"]
        for speech in (
            "I kept notes on that — teal, like you said.",
            "The weather's rough today, stay in.",
            "Your files metaphor makes sense to me.",
            "Check your calendar habit, not mine.",
        ):
            with self.subTest(speech=speech):
                self.assertFalse(
                    mentions_known_connector_or_service(speech, names)
                )

    def test_connector_promotion_still_counts(self) -> None:
        from server.assistant_api.runtime import mentions_known_connector_or_service

        names = ["notes", "web_search", "codex_cloud"]
        for speech in (
            "Want me to connect web search for that?",
            "I could ask Codex to fix it.",
            "There's a whole connector for this.",
            "You should hook up the notes service.",
        ):
            with self.subTest(speech=speech):
                self.assertTrue(
                    mentions_known_connector_or_service(speech, names)
                )

    def test_casual_answer_mentioning_notes_survives_the_guard(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="Teal. I kept notes on that one.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="whats my favorite color"))

        self.assertEqual(response.speech, "Teal. I kept notes on that one.")


class OrphanScopeAnswerTests(unittest.TestCase):
    def test_scope_shaped_answer_without_question_gets_truthful_server_reply(
        self,
    ) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(speech="Project-1 is now created and I'm inside it.")
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        for text in ("project-1 only", "globally"):
            with self.subTest(text=text):
                response = runtime.respond(TerminalMessage(text=text))
                self.assertEqual(response.response_source, "server")
                self.assertIn("No scope question is open", response.speech)
        self.assertIsNone(provider.last_request)


class ConnectorGroundingTests(unittest.TestCase):
    def test_grounding_lines_list_real_connectors_and_rules(self) -> None:
        runtime = AssistantRuntime()

        lines = runtime.connector_grounding_lines()
        joined = "\n".join(lines)

        for name in ("Codex", "github", "calendar", "web search", "notes"):
            self.assertIn(name, joined)
        self.assertNotIn("codex_cloud", joined)
        self.assertIn("ONLY these exist", joined)
        self.assertIn("quiet inventory", joined)
        self.assertIn("Do not volunteer connector names", joined)
        self.assertIn("never collect usernames, passwords, or API keys", joined)

    def test_grounding_lines_injected_into_model_system_prompt(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="ok"))
        runtime = AssistantRuntime(reasoning_provider=provider)

        runtime.respond(TerminalMessage(text="tell me about your tools"))

        system_prompt = provider.last_request.messages[0].content
        self.assertIn("Real connectors are quiet inventory", system_prompt)
        self.assertIn("Codex", system_prompt)
        self.assertNotIn("codex_cloud", system_prompt)

    def test_connect_codex_returns_real_step_without_calling_model(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="connect codex"))

        self.assertIsNone(provider.last_request)
        self.assertIn("Codex", response.speech)
        self.assertNotIn("codex_cloud", response.speech)
        self.assertEqual(response.needs_connect, "codex_cloud")
        self.assertNotIn("MODEL SPOKE", response.speech)

    def test_connect_chatgpt_alias_returns_codex_cloud_connect_need(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="help me connect ChatGPT"))

        self.assertIsNone(provider.last_request)
        self.assertIn("ChatGPT", response.speech)
        self.assertNotIn("codex_cloud", response.speech)
        self.assertEqual(response.needs_connect, "codex_cloud")

    def test_codex_cloud_without_stored_key_is_not_reported_connected(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)

        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        connector_repository = ConnectorRepository(connection)
        registry = ServiceRegistry()
        registry.register(FakeCodexConnector())
        connector_repository.seed_from_registry(registry)
        connector_repository.create_connection(
            user_id="user-1",
            connector_name="codex_cloud",
            status="connected",
        )

        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(
            reasoning_provider=provider,
            service_registry=registry,
            connector_repository=connector_repository,
            connector_user_id="user-1",
        )

        response = runtime.respond(TerminalMessage(text="connect ChatGPT"))

        self.assertEqual(runtime.connector_status_for("codex_cloud"), "not_connected")
        self.assertIn("ChatGPT", response.speech)
        self.assertIn("not connected", response.speech)
        self.assertNotIn("codex_cloud", response.speech)
        self.assertNotIn("pile", response.speech.lower())
        self.assertEqual(response.needs_connect, "codex_cloud")
        self.assertNotIn("Already in the pile", response.speech)

    def test_bare_connect_lists_real_connectors(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="please connect it"))

        self.assertIsNone(provider.last_request)
        self.assertIn("Codex", response.content or "")
        self.assertNotIn("codex_cloud", response.content or "")
        self.assertIn("github", response.content or "")

    def test_connecting_global_codex_inside_project_still_asks_scope(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)

        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        runtime = AssistantRuntime(
            connected_services={"codex_cloud"},
            project_repository=ProjectRepository(connection),
            project_user_id="user-1",
        )
        runtime.respond(TerminalMessage(text="create project ponchii"))

        response = runtime.respond(TerminalMessage(text="connect ChatGPT"))

        self.assertIn("project ponchii only, or globally", response.speech)
        self.assertNotIn("project-specific config", response.speech)
        self.assertNotIn("permissions", response.speech)
        self.assertNotIn("pile", response.speech.lower())

    def test_connect_it_resolves_recently_mentioned_connector(self) -> None:
        provider = SequenceReasoningProvider(("Sure.",))
        runtime = AssistantRuntime(reasoning_provider=provider)

        runtime.respond(TerminalMessage(text="my teacher said use github with ssh"))
        response = runtime.respond(TerminalMessage(text="okay connect it"))

        self.assertIn("github", response.speech)
        self.assertIn("approved connector UI", response.speech)

    def test_internal_connector_is_not_presented_as_connectable(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="connect notes"))

        self.assertIn("built in", response.speech)
        self.assertNotIn("MODEL SPOKE", response.speech)

    def test_status_question_uses_deterministic_connector_status(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="model handles it"))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="is github connected yet?"))

        self.assertIsNone(provider.last_request)
        self.assertIn("github is not connected yet", response.speech)
        self.assertNotIn("pile", response.speech.lower())

    def test_chatgpt_status_question_uses_chatgpt_display_name(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="model handles it"))
        runtime = AssistantRuntime(
            connected_services={"codex_cloud"},
            reasoning_provider=provider,
        )

        response = runtime.respond(TerminalMessage(text="is ChatGPT connected?"))

        self.assertIsNone(provider.last_request)
        self.assertIn("ChatGPT is connected for your account", response.speech)
        self.assertNotIn("codex_cloud", response.speech)


class ProjectRuntimeTests(unittest.TestCase):
    def _runtime(
        self,
        reasoning_provider=None,
    ) -> tuple[AssistantRuntime, sqlite3.Connection]:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)

        user_repository = UserRepository(connection)
        user_repository.upsert(UserRecord(id="user-1", display_name="O"))
        project_repository = ProjectRepository(connection)
        kwargs = {
            "project_repository": project_repository,
            "project_note_repository": ProjectNoteRepository(connection),
            "project_user_id": "user-1",
            "user_repository": user_repository,
            "queued_task_repository": QueuedTaskRepository(connection),
            "queued_task_user_id": "user-1",
            "task_repository": TaskRepository(connection),
            "task_user_id": "user-1",
        }
        if reasoning_provider is not None:
            kwargs["reasoning_provider"] = reasoning_provider
        runtime = AssistantRuntime(**kwargs)
        return runtime, connection

    def test_parse_project_command_accepts_natural_language_phrases(self) -> None:
        cases = [
            ("what project are we in?", ("current", "")),
            ("which project are we in", ("current", "")),
            ("what project am i in.", ("current", "")),
            ("what project is this!", ("current", "")),
            ("what's the current project", ("current", "")),
            ("whats the current project", ("current", "")),
            ("what is the current project", ("current", "")),
            ("list my projects", ("list", "")),
            ("show my projects", ("list", "")),
            ("show projects", ("list", "")),
            ("my projects", ("list", "")),
            ("what projects do i have", ("list", "")),
            ("what projects are there", ("list", "")),
            ("plan work for Blob.", ("plan", "Blob")),
            ("plan work on demo!", ("plan", "demo")),
            ("make a plan for alpha?", ("plan", "alpha")),
            ("draft a plan for beta", ("plan", "beta")),
            ("what's the plan?", ("plan_show", "")),
            ("whats the plan", ("plan_show", "")),
            ("what is the plan", ("plan_show", "")),
            ("show the plan", ("plan_show", "")),
            ("show me the plan", ("plan_show", "")),
            ("how's it going", ("status", "")),
            ("how is the project going", ("status", "")),
            ("project status", ("status", "")),
            ("what's next", ("status", "")),
            ("whats next", ("status", "")),
            ("what is next", ("status", "")),
        ]

        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(parse_project_command(text, text.lower()), expected)

        for text in (
            "what's the planet",
            "planning my day",
            "explain the plan of the movie",
        ):
            with self.subTest(text=text):
                self.assertIsNone(parse_project_command(text, text.lower()))

    def test_create_project_enters_it_and_reports_current_project(self) -> None:
        runtime, _connection = self._runtime()

        response = runtime.respond(TerminalMessage(text="create project ponchii"))

        self.assertIn("created", response.speech)
        self.assertIn("inside", response.speech)
        self.assertEqual(response.current_project, "ponchii")
        self.assertEqual(runtime.current_project().name, "ponchii")

    def test_duplicate_create_enters_existing_project_without_recreating(self) -> None:
        runtime, _connection = self._runtime()
        runtime.respond(TerminalMessage(text="create project ponchii"))

        response = runtime.respond(TerminalMessage(text="create project ponchii"))
        projects = runtime.project_repository.list_for_user("user-1")

        self.assertEqual(len(projects), 1)
        self.assertIn("already exists", response.speech)
        self.assertEqual(response.current_project, "ponchii")

    def test_enter_project_switches_current_project(self) -> None:
        runtime, _connection = self._runtime()
        runtime.respond(TerminalMessage(text="create project ponchii"))
        runtime.respond(TerminalMessage(text="create project blob"))

        response = runtime.respond(TerminalMessage(text="enter project ponchii"))

        self.assertIn("Inside ponchii", response.speech)
        self.assertEqual(response.current_project, "ponchii")
        self.assertEqual(runtime.current_project().name, "ponchii")

    def test_bare_project_reports_current_project(self) -> None:
        runtime, _connection = self._runtime()
        runtime.respond(TerminalMessage(text="create project ponchii"))

        response = runtime.respond(TerminalMessage(text="project"))

        self.assertIn("Current project: ponchii", response.speech)
        self.assertEqual(response.current_project, "ponchii")

    def test_open_conversation_prompt_includes_current_project(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Model saw it."))
        runtime, _connection = self._runtime(reasoning_provider=provider)
        runtime.respond(TerminalMessage(text="create project demo"))
        runtime.respond(TerminalMessage(text="enter project demo"))

        runtime.respond(TerminalMessage(text="why is this hard?"))

        self.assertIsNotNone(provider.last_request)
        system_prompt = provider.last_request.messages[0].content
        self.assertIn("Server current project:", system_prompt)
        self.assertIn("- name: demo", system_prompt)

    def test_project_create_adds_overview_note_and_prompt_context(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Model saw it."))
        runtime, _connection = self._runtime(reasoning_provider=provider)

        runtime.respond(TerminalMessage(text="create project demo: Ship the MVP"))
        project = runtime.current_project()
        self.assertIsNotNone(project)
        notes = runtime.project_note_repository.list_for_project(project.id)
        overview_notes = [note for note in notes if note.title == "Overview"]

        self.assertEqual(len(overview_notes), 1)
        self.assertIn("Purpose: Ship the MVP", overview_notes[0].body)

        shown = runtime.respond(TerminalMessage(text="project"))
        runtime.respond(TerminalMessage(text="why is this hard?"))

        self.assertIn("Overview:", shown.content or "")
        self.assertIn("Purpose: Ship the MVP", shown.content or "")
        self.assertIsNotNone(provider.last_request)
        system_prompt = provider.last_request.messages[0].content
        self.assertIn("Server project overview note:", system_prompt)
        self.assertIn("Purpose: Ship the MVP", system_prompt)

    def test_project_overview_note_updates_instead_of_duplication(self) -> None:
        runtime, _connection = self._runtime()
        runtime.respond(TerminalMessage(text="create project demo"))

        runtime.respond(
            TerminalMessage(
                text="project note demo: Overview: Focus on the mobile app first."
            )
        )

        notes = runtime.project_note_repository.list_for_project(
            runtime.current_project().id
        )
        overview_notes = [note for note in notes if note.title == "Overview"]
        self.assertEqual(len(overview_notes), 1)
        self.assertIn("mobile app first", overview_notes[0].body)

    def test_plan_work_creates_and_updates_single_plan_note_offline(self) -> None:
        runtime, _connection = self._runtime()
        runtime.respond(TerminalMessage(text="create project demo"))

        response = runtime.respond(TerminalMessage(text="plan work for demo"))

        self.assertEqual(response.current_project, "demo")
        self.assertTrue(response.content)
        self.assertNotIn(response.content, response.speech)
        self.assertEqual(runtime.current_project().name, "demo")
        notes = runtime.project_note_repository.list_for_project(
            runtime.current_project().id
        )
        plan_notes = [note for note in notes if note.title == "Plan"]
        self.assertEqual(len(plan_notes), 1)

        second = runtime.respond(TerminalMessage(text="plan work for demo"))

        self.assertTrue(second.content)
        notes = runtime.project_note_repository.list_for_project(
            runtime.current_project().id
        )
        plan_notes = [note for note in notes if note.title == "Plan"]
        self.assertEqual(len(plan_notes), 1)

    def test_plan_work_provider_revises_existing_plan_context(self) -> None:
        provider = SequenceReasoningProvider(
            (
                "Goal: Ship demo.\n\nNext steps:\n- [ ] First provider step\n\nBlockers: none.",
                "Goal: Revise demo.\n\nNext steps:\n- [ ] Second provider step\n\nBlockers: none.",
            )
        )
        runtime, _connection = self._runtime(reasoning_provider=provider)
        runtime.respond(TerminalMessage(text="create project demo: Ship the demo"))

        runtime.respond(TerminalMessage(text="plan work for demo"))
        runtime.respond(TerminalMessage(text="plan work for demo"))

        self.assertEqual(len(provider.requests), 2)
        second_prompt = provider.requests[1].messages[0].content
        self.assertIn("Project name: demo", second_prompt)
        self.assertIn("Ship the demo", second_prompt)
        self.assertIn("Existing Plan body:", second_prompt)
        self.assertIn("First provider step", second_prompt)
        notes = runtime.project_note_repository.list_for_project(
            runtime.current_project().id
        )
        self.assertEqual(len([note for note in notes if note.title == "Plan"]), 1)

    def test_show_plan_returns_current_project_plan_body(self) -> None:
        runtime, _connection = self._runtime()
        runtime.respond(TerminalMessage(text="create project demo"))
        planned = runtime.respond(TerminalMessage(text="plan work for demo"))

        shown = runtime.respond(TerminalMessage(text="what's the plan"))

        self.assertEqual(shown.current_project, "demo")
        self.assertEqual(shown.content, planned.content)
        self.assertNotIn(planned.content, shown.speech)

    def test_project_status_keeps_text_and_adds_queue_capsule_and_codex_cards(self) -> None:
        runtime, _connection = self._runtime()
        runtime.respond(TerminalMessage(text="create project demo: Ship the demo"))
        planned = runtime.respond(TerminalMessage(text="plan work for demo"))
        runtime.respond(TerminalMessage(text="add task Fix the wake flow"))
        runtime.task_repository.create_current(
            user_id="user-1",
            objective="Prepare the demo",
            next_action="Run the rehearsal",
        )
        runtime.activity_events.extend(
            (
                ServiceActivityEvent(
                    service_name="codex_cloud",
                    action_name="ask_code",
                    status="success",
                    summary="Codex answered.",
                ),
                ServiceActivityEvent(
                    service_name="codex_cloud",
                    action_name="submit_task",
                    status="approval_required",
                    summary="Approval needed.",
                ),
            )
        )

        response = runtime.respond(TerminalMessage(text="how's it going"))

        self.assertEqual(response.response_source, "server")
        self.assertIn(planned.content, response.content)
        self.assertIn("Fix the wake flow", response.content)
        self.assertIn("Current task capsule (user-wide)", response.content)
        feed = response.blocks[0]
        self.assertEqual(feed["type"], "feed")
        stats = {child["label"]: child for child in feed["children"]}
        self.assertEqual(stats["Project status"]["value"], "active")
        self.assertEqual(stats["Task queue"]["value"], "1")
        self.assertEqual(stats["Current capsule"]["value"], "active")
        self.assertEqual(stats["Codex dispatches"]["value"], "1")
        self.assertNotIn("max", stats["Codex dispatches"])

    def test_show_plan_without_current_project_falls_through(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Ordinary next."))
        runtime, _connection = self._runtime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="what's next"))

        self.assertEqual(response.speech, "Ordinary next.")
        self.assertIsNotNone(provider.last_request)

    def test_show_plan_without_plan_note_nudges_to_plan_project(self) -> None:
        runtime, _connection = self._runtime()
        runtime.respond(TerminalMessage(text="create project demo"))

        response = runtime.respond(TerminalMessage(text="what's the plan"))

        self.assertIn('Say "plan work for demo"', response.speech)
        self.assertFalse(response.content)
        self.assertEqual(response.current_project, "demo")

    def test_current_project_persists_through_user_repository(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)

        user_repository = UserRepository(connection)
        user_repository.upsert(UserRecord(id="user-1", display_name="O"))
        project_repository = ProjectRepository(connection)
        first_runtime = AssistantRuntime(
            project_repository=project_repository,
            project_note_repository=ProjectNoteRepository(connection),
            project_user_id="user-1",
            user_repository=user_repository,
        )
        first_runtime.respond(TerminalMessage(text="create project demo"))

        second_runtime = AssistantRuntime(
            project_repository=ProjectRepository(connection),
            project_note_repository=ProjectNoteRepository(connection),
            project_user_id="user-1",
            user_repository=UserRepository(connection),
        )

        self.assertEqual(second_runtime.current_project().name, "demo")


class CodexDoLoopTests(unittest.TestCase):
    def _runtime(self):
        registry = ServiceRegistry()
        connector = FakeCodexConnector()
        registry.register(connector)
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services={"codex_cloud"},
            reasoning_provider=provider,
        )
        return runtime, connector, provider

    def test_connect_codex_then_use_it_runs_codex(self) -> None:
        runtime, connector, provider = self._runtime()

        offer = runtime.respond(TerminalMessage(text="connect codex cloud"))
        ask = runtime.respond(TerminalMessage(text="yes i want to use it"))
        result = runtime.respond(
            TerminalMessage(text="memoize a heavy react component")
        )

        self.assertIn("connected", offer.speech.lower())
        self.assertIn("Codex", offer.speech)
        self.assertIn("account", offer.speech.lower())
        self.assertIn("global", offer.speech.lower())
        self.assertNotIn("codex_cloud", offer.speech)
        self.assertNotIn("pile", offer.speech.lower())
        self.assertIn("What should I send to Codex", ask.speech)
        # The model was never asked to speak — Codex actually ran.
        self.assertIsNone(provider.last_request)
        self.assertIsNotNone(connector.last_request)
        self.assertEqual(connector.last_request.action_name, "ask_code")
        self.assertEqual(
            connector.last_request.parameters["prompt"],
            "memoize a heavy react component",
        )
        self.assertIn("Use useCallback to memoize.", result.content)

    def test_direct_coding_request_runs_codex(self) -> None:
        runtime, connector, provider = self._runtime()

        result = runtime.respond(TerminalMessage(text="fix this bug in my loop"))

        self.assertIsNotNone(connector.last_request)
        self.assertEqual(connector.last_request.action_name, "ask_code")
        self.assertIn("Use useCallback to memoize.", result.content)
        self.assertIsNone(provider.last_request)

    def test_ask_codex_to_extracts_the_task(self) -> None:
        runtime, connector, provider = self._runtime()

        runtime.respond(TerminalMessage(text="ask codex to add a debounce helper"))

        self.assertIsNotNone(connector.last_request)
        self.assertEqual(connector.last_request.action_name, "ask_code")
        self.assertEqual(
            connector.last_request.parameters["prompt"], "add a debounce helper"
        )

    def test_write_request_requires_approval_before_running(self) -> None:
        runtime, connector, provider = self._runtime()

        pending = runtime.respond(
            TerminalMessage(text="ask codex to refactor and commit the auth module")
        )

        # Write-ish work goes through submit_task, which is approval-gated: Codex
        # must NOT run until approved.
        self.assertIsNone(connector.last_request)
        self.assertTrue(runtime.pending_approvals)

    def test_use_codex_when_not_connected_nudges_connect(self) -> None:
        registry = ServiceRegistry()
        connector = FakeCodexConnector()
        registry.register(connector)
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services=set(),
            reasoning_provider=provider,
        )

        response = runtime.respond(TerminalMessage(text="use codex"))

        self.assertIn("not connected yet", response.speech)
        self.assertIsNone(connector.last_request)
        self.assertIsNone(provider.last_request)

    def test_bare_codex_mention_is_not_hijacked(self) -> None:
        runtime, connector, provider = self._runtime()

        runtime.respond(
            TerminalMessage(text="give me a suggestion on what to do in codex")
        )

        # Conversation about codex must reach the model, not run a Codex call.
        self.assertIsNotNone(provider.last_request)
        self.assertIsNone(connector.last_request)

    def test_awaiting_codex_prompt_can_be_cancelled(self) -> None:
        runtime, connector, provider = self._runtime()

        runtime.respond(TerminalMessage(text="use codex"))
        cancelled = runtime.respond(TerminalMessage(text="never mind"))

        self.assertIn("nothing sent to Codex", cancelled.speech)
        self.assertIsNone(connector.last_request)
        self.assertFalse(runtime.reflex_state.awaiting_codex_prompt)


def _fake_weather_http(url, params):
    if "geocoding" in url:
        return {
            "results": [
                {
                    "name": "Stockholm",
                    "country": "Sweden",
                    "latitude": 59.33,
                    "longitude": 18.07,
                }
            ]
        }
    return {
        "current": {
            "temperature_2m": 7.2,
            "relative_humidity_2m": 81,
            "wind_speed_10m": 12.0,
            "weather_code": 3,
        }
    }


def _weather_tool_speech(location: str) -> str:
    return (
        "```blob-tool\n"
        '{"connector":"weather","action":"current","parameters":'
        f'{{"location":"{location}"}}}}\n'
        "```"
    )


class WeatherDoLoopTests(unittest.TestCase):
    def test_weather_in_place_fetches_and_splits_speech_from_content(self) -> None:
        from unittest import mock

        provider = FixedReasoningProvider(
            ReasoningResponse(speech=_weather_tool_speech("Stockholm"))
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        with mock.patch(
            "server.connectors.weather._http_json", side_effect=_fake_weather_http
        ):
            response = runtime.respond(
                TerminalMessage(text="what is the weather in Stockholm")
            )

        # The model proposes; the server executes and keeps exact data in content.
        self.assertIsNotNone(provider.last_request)
        self.assertIn(
            "weather.current(location:string required)",
            provider.last_request.messages[0].content,
        )
        self.assertEqual(response.caption, "Weather")
        self.assertNotIn("Stockholm", response.speech)
        content = json.loads(response.content)
        self.assertEqual(content["tool"], "weather.current")
        self.assertEqual(content["data"]["location"], "Stockholm, Sweden")
        self.assertEqual(content["data"]["description"], "overcast")
        self.assertEqual(content["data"]["temperature_c"], 7.2)

    def test_weather_without_location_asks_then_fetches(self) -> None:
        from unittest import mock

        provider = SequenceReasoningProvider(
            (
                "Which place should I check?",
                _weather_tool_speech("Stockholm"),
            )
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        ask = runtime.respond(TerminalMessage(text="fetch some weather info"))
        self.assertIn("Which place", ask.speech)

        with mock.patch(
            "server.connectors.weather._http_json", side_effect=_fake_weather_http
        ):
            result = runtime.respond(TerminalMessage(text="stockholm"))

        self.assertEqual(
            json.loads(result.content)["data"]["location"],
            "Stockholm, Sweden",
        )
        self.assertEqual(len(provider.requests), 2)

    def test_recurring_weather_stays_a_routine_not_a_fetch(self) -> None:
        # "every morning" is a routine, not a one-shot lookup: it must NOT hit the
        # weather connector.
        from unittest import mock

        runtime = AssistantRuntime()

        with mock.patch(
            "server.connectors.weather._http_json", side_effect=_fake_weather_http
        ) as http:
            response = runtime.respond(
                TerminalMessage(text="give me the weather every morning")
            )

        http.assert_not_called()
        self.assertIn("global routine", response.speech)
        self.assertIsNone(runtime.reflex_state.pending_routine_location)


class WeatherConnectorTests(unittest.TestCase):
    def test_current_weather_returns_structured_data(self) -> None:
        from unittest import mock

        from server.connectors.weather import WeatherConnector

        request = ServiceRequest(
            service_name="weather",
            action_name="current",
            parameters={"location": "Stockholm"},
        )
        with mock.patch(
            "server.connectors.weather._http_json", side_effect=_fake_weather_http
        ):
            result = WeatherConnector().run(request)

        self.assertTrue(result.ok)
        self.assertEqual(result.data["location"], "Stockholm, Sweden")
        self.assertEqual(result.data["description"], "overcast")

    def test_missing_location_is_missing_input(self) -> None:
        from server.connectors.services import ServiceResultStatus
        from server.connectors.weather import WeatherConnector

        result = WeatherConnector().run(
            ServiceRequest(service_name="weather", action_name="current")
        )
        self.assertEqual(result.status, ServiceResultStatus.MISSING_INPUT)


if __name__ == "__main__":
    unittest.main()
