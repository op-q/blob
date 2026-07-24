import asyncio
import os
import time
import tempfile
import unittest
import importlib.util
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

from server.assistant_api.app import create_app
from server.assistant_api.http import (
    assistant_response_to_dict,
    create_fastapi_app,
    should_start_background_work,
)
from server.assistant_api.runtime import AssistantRuntime
from server.assistant_api.runtime_cache import cached_runtime_provider
from server.assistant_api.session import AssistantResponse, FaceState, TerminalMessage
from server.auth.supabase import SupabaseUser
from server.connectors.builtin import default_connectors
from server.connectors.services import (
    ServiceAction,
    ServiceRegistry,
    ServiceRequest,
    ServiceResult,
)
from server.storage import (
    AutopilotActivityRepository,
    AutopilotPermissionRepository,
    ConnectorRepository,
    MemoryRepository,
    PendingDeliveryRepository,
    ProjectNoteRepository,
    ProjectRepository,
    ScheduledItemRepository,
    TaskRepository,
    UserRecord,
    UserRepository,
    initialize_database,
)
from server.autopilot import CycleResult
from server.reasoning.models import ReasoningRequest, ReasoningResponse


@unittest.skipUnless(importlib.util.find_spec("fastapi"), "FastAPI is optional")
class HttpApiTests(unittest.TestCase):
    def setUp(self) -> None:
        # Route/serialization tests isolate themselves from hosted billing.
        # Entitlement behavior, including fail-closed infra cases, is covered
        # in tests/test_http_entitlement_gate.py.
        patcher = mock.patch(
            "server.assistant_api.http._caller_is_entitled",
            return_value=True,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_response_serializer_omits_or_includes_optional_face_controls(self) -> None:
        minimal = assistant_response_to_dict(
            AssistantResponse(
                face_state=FaceState.IDLE,
                caption="Ready",
                speech="Here.",
            )
        )
        rich = assistant_response_to_dict(
            AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Focused",
                speech="Locked in.",
                current_project="ponchii",
                response_source="model:fixed",
                energy=0.62,
                prop=1,
                face_variant="squint",
                face_intensity=0.85,
            )
        )

        self.assertNotIn("energy", minimal)
        self.assertNotIn("prop", minimal)
        self.assertIsNone(minimal["needs_connect"])
        self.assertEqual(rich["energy"], 0.62)
        self.assertEqual(rich["current_project"], "ponchii")
        self.assertEqual(rich["response_source"], "model:fixed")
        self.assertEqual(rich["prop"], 1)
        self.assertEqual(rich["face_variant"], "squint")
        self.assertEqual(rich["face_intensity"], 0.85)

    def test_response_serializer_blocks_channel_is_additive_to_content(self) -> None:
        from server.ui import NewsCard

        text_only = assistant_response_to_dict(
            AssistantResponse(
                face_state=FaceState.IDLE,
                caption="Ready",
                speech="Here.",
                content="plain string content, unchanged",
            )
        )
        with_blocks = assistant_response_to_dict(
            AssistantResponse(
                face_state=FaceState.IDLE,
                caption="Ready",
                speech="Here's your briefing.",
                content="fallback text for clients that ignore blocks",
                blocks=(NewsCard(
                    title="Headline",
                    source="src",
                    summary="sum",
                    expanded_body="body",
                ).as_dict(),),
            )
        )

        # Old/thin clients that only know `content` keep working untouched.
        self.assertIsNone(text_only["blocks"])
        self.assertEqual(text_only["content"], "plain string content, unchanged")

        self.assertEqual(with_blocks["content"], "fallback text for clients that ignore blocks")
        self.assertEqual(len(with_blocks["blocks"]), 1)
        self.assertEqual(with_blocks["blocks"][0]["type"], "news_card")
        self.assertEqual(with_blocks["blocks"][0]["title"], "Headline")

    def test_health_route_serializes_server_owned_status(self) -> None:
        app = create_fastapi_app(create_app(runtime=AssistantRuntime()))
        route = route_endpoint(app, "/health")

        payload = route()

        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["name"], "assistant-api")
        self.assertIn("reasoning_provider", payload)
        self.assertIn("elevenlabs_configured", payload)
        self.assertNotIn("elevenlabs_key_fingerprint", payload)
        self.assertNotIn("elevenlabs_voice_fingerprint", payload)

    def test_session_route_serializes_opening_live_events(self) -> None:
        app = create_fastapi_app(create_app(runtime=AssistantRuntime()))
        route = route_endpoint(app, "/v1/sessions")

        payload = route(FakeRequest({}))

        self.assertIn("session_id", payload)
        self.assertEqual(payload["events"][0]["type"], "session.created")
        self.assertEqual(payload["events"][0]["payload"]["mic_open"], False)

    def test_connector_routes_read_and_update_stored_connection_status(self) -> None:
        runtime, connection = runtime_with_connector_repository()
        self.addCleanup(connection.close)
        app = create_fastapi_app(create_app(runtime=runtime))

        list_route = route_endpoint(app, "/v1/connectors")
        connect_route = route_endpoint(app, "/v1/connectors/{connector_name}/connect")
        disconnect_route = route_endpoint(
            app,
            "/v1/connectors/{connector_name}/disconnect",
        )

        before = list_route(FakeRequest({}))
        connected = asyncio.run(connect_route("web_search", FakeRequest({})))
        after_connect = list_route(FakeRequest({}))
        disconnected = asyncio.run(
            disconnect_route("web_search", FakeRequest({}))
        )
        after_disconnect = list_route(FakeRequest({}))

        self.assertEqual(before["connectors"][0]["status"], "not_connected")
        self.assertEqual(connected["status"], "connected")
        self.assertEqual(connected["response"]["face_state"], "done")
        self.assertEqual(after_connect["connectors"][0]["status"], "connected")
        self.assertEqual(disconnected["status"], "not_connected")
        self.assertEqual(after_disconnect["connectors"][0]["status"], "not_connected")

    def test_connector_list_rows_carry_client_card_metadata(self) -> None:
        runtime, connection = runtime_with_connector_repository()
        self.addCleanup(connection.close)
        app = create_fastapi_app(create_app(runtime=runtime))
        list_route = route_endpoint(app, "/v1/connectors")

        rows = {row["name"]: row for row in list_route(FakeRequest({}))["connectors"]}

        row = rows["web_search"]
        self.assertEqual(row["label"], "Web Search")
        self.assertEqual(row["auth_type"], "api_key")
        self.assertEqual(row["key_url"], "https://brave.com/search/api/")

    def test_connector_http_scope_is_validated_and_exact_scope_is_reported(self) -> None:
        runtime, connection = runtime_with_connector_repository()
        self.addCleanup(connection.close)
        projects = ProjectRepository(connection)
        project = projects.create(user_id="user-1", name="A")
        UserRepository(connection).upsert(UserRecord(id="user-2", display_name="N"))
        hidden_project = projects.create(user_id="user-2", name="Hidden")
        runtime.enter_project(project)
        app = create_fastapi_app(create_app(runtime=runtime))
        list_route = route_endpoint(app, "/v1/connectors")
        connect_route = route_endpoint(app, "/v1/connectors/{connector_name}/connect")
        disconnect_route = route_endpoint(
            app,
            "/v1/connectors/{connector_name}/disconnect",
        )

        before = list_route(FakeRequest({}))
        runtime.respond(TerminalMessage(text="connect web search"))
        runtime.respond(TerminalMessage(text="this project"))
        selected = list_route(FakeRequest({}))
        project_connected = asyncio.run(
            connect_route(
                "web_search",
                FakeRequest({"project_id": project.id}),
            )
        )
        global_connected = asyncio.run(
            connect_route("web_search", FakeRequest({}))
        )
        project_disconnected = asyncio.run(
            disconnect_route(
                "web_search",
                FakeRequest({"project_id": project.id}),
            )
        )

        self.assertEqual(
            before["connect_scopes"]["web_search"],
            {"scope": "unselected", "project_name": "A"},
        )
        self.assertEqual(
            selected["connect_scopes"]["web_search"],
            {
                "scope": "project",
                "project_id": project.id,
                "project_name": "A",
            },
        )
        self.assertEqual(project_connected["status"], "connected")
        self.assertEqual(project_connected["project_id"], project.id)
        self.assertEqual(global_connected["status"], "connected")
        self.assertEqual(project_disconnected["status"], "not_connected")
        self.assertEqual(runtime.connector_status_for("web_search"), "connected")

        from fastapi import HTTPException

        with self.assertRaises(HTTPException) as raised:
            asyncio.run(
                connect_route(
                    "web_search",
                    FakeRequest({"project_id": hidden_project.id}),
                )
            )
        self.assertEqual(raised.exception.status_code, 404)

    def test_mcp_admit_route_evaluates_and_persists_candidate(self) -> None:
        runtime, connection = runtime_with_connector_repository()
        self.addCleanup(connection.close)
        app = create_fastapi_app(create_app(runtime=runtime))
        admit_route = route_endpoint(app, "/v1/connectors/mcp/admit")

        payload = asyncio.run(
            admit_route(
                FakeRequest(
                    {
                        "name": "Playwright",
                        "docs_url": "https://github.com/microsoft/playwright-mcp",
                        "command": "npx @playwright/mcp",
                        "actions": "browser_snapshot, browser_click",
                    }
                )
            )
        )

        self.assertEqual(payload["status"], "greenlit")
        self.assertEqual(payload["response"]["face_state"], "done")
        self.assertIn(
            "Saved connector: playwright (pending_review)",
            payload["response"]["content"],
        )
        self.assertNotIn("pending_review", payload["response"]["speech"])

    def test_mcp_admit_route_is_truthful_about_thin_candidates(self) -> None:
        runtime, connection = runtime_with_connector_repository()
        self.addCleanup(connection.close)
        app = create_fastapi_app(create_app(runtime=runtime))
        admit_route = route_endpoint(app, "/v1/connectors/mcp/admit")

        thin = asyncio.run(
            admit_route(FakeRequest({"name": "mystery", "command": "npx mystery"}))
        )

        self.assertEqual(thin["status"], "needs_more_info")
        self.assertIn("docs_url", thin["response"]["content"])

        from fastapi import HTTPException

        with self.assertRaises(HTTPException) as raised:
            asyncio.run(admit_route(FakeRequest({"command": "npx mystery"})))
        self.assertEqual(raised.exception.status_code, 400)

    def test_mcp_http_admission_records_only_the_validated_project_scope(self) -> None:
        runtime, connection = runtime_with_connector_repository()
        self.addCleanup(connection.close)
        projects = ProjectRepository(connection)
        project = projects.create(user_id="user-1", name="A")
        app = create_fastapi_app(create_app(runtime=runtime))
        admit_route = route_endpoint(app, "/v1/connectors/mcp/admit")

        payload = asyncio.run(
            admit_route(
                FakeRequest(
                    {
                        "name": "ProjectTools",
                        "docs_url": "https://github.com/blob/projecttools-mcp",
                        "command": "npx @blob/projecttools-mcp",
                        "actions": "search_notes",
                        "project_id": project.id,
                    }
                )
            )
        )

        scoped = ConnectorRepository(connection).get_connection(
            "user-1",
            "projecttools",
            project_id=project.id,
        )
        self.assertEqual(payload["status"], "greenlit")
        self.assertEqual(payload["project_id"], project.id)
        self.assertIn("Scope: to project A only", payload["response"]["content"])
        self.assertEqual(scoped.status, "connected")
        self.assertIsNone(
            ConnectorRepository(connection).get_connection(
                "user-1",
                "projecttools",
            )
        )
        self.assertIn(
            "projecttools",
            [record.connector_name for record in projects.list_connectors(project.id)],
        )

    def test_authenticated_http_state_is_isolated_by_verified_user_id(self) -> None:
        hosted_mode = mock.patch.dict("os.environ", {"BLOB_MODE": "hosted"})
        hosted_mode.start()
        self.addCleanup(hosted_mode.stop)
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)

        registry = ServiceRegistry()
        for connector in default_connectors():
            registry.register(connector)
        ConnectorRepository(connection).seed_from_registry(registry)

        def runtime_for_user(user_id: str | None) -> AssistantRuntime:
            resolved_user_id = user_id or "local-terminal"
            UserRepository(connection).upsert(
                UserRecord(id=resolved_user_id, display_name=resolved_user_id)
            )
            return AssistantRuntime(
                service_registry=registry,
                memory_repository=MemoryRepository(connection),
                memory_user_id=resolved_user_id,
                connector_repository=ConnectorRepository(connection),
                connector_user_id=resolved_user_id,
                task_repository=TaskRepository(connection),
                task_user_id=resolved_user_id,
                project_repository=ProjectRepository(connection),
                project_note_repository=ProjectNoteRepository(connection),
                project_user_id=resolved_user_id,
            )

        app = create_fastapi_app(create_app(runtime_for_user=runtime_for_user))
        connect_route = route_endpoint(app, "/v1/connectors/{connector_name}/connect")
        connectors_route = route_endpoint(app, "/v1/connectors")
        message_route = route_endpoint(app, "/v1/message")
        task_route = route_endpoint(app, "/v1/task")

        user_a = FakeRequest({"key": "sk-user-a"}, auth_headers("token-a"))
        user_b = FakeRequest({}, auth_headers("token-b"))

        import server.auth.supabase as supabase

        original_client = supabase.SupabaseAuthClient
        supabase.SupabaseAuthClient = FakeSupabaseAuthClient
        self.addCleanup(lambda: setattr(supabase, "SupabaseAuthClient", original_client))

        with patched_env("SUPABASE_URL", "https://project.supabase.co"):
            with patched_env("SUPABASE_PUBLISHABLE_KEY", "publishable"):
                with patched_env(
                    "BLOB_ENCRYPTION_KEY",
                    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
                ):
                    connected = asyncio.run(connect_route("codex_cloud", user_a))
                    asyncio.run(
                        message_route(
                            FakeRequest(
                                {"text": "remember preference: pineapple tea"},
                                auth_headers("token-a"),
                            )
                        )
                    )
                    asyncio.run(
                        message_route(
                            FakeRequest(
                                {"text": "/task start Build the tiny isolation test"},
                                auth_headers("token-a"),
                            )
                        )
                    )
                    asyncio.run(
                        message_route(
                            FakeRequest(
                                {"text": "create project private-alpha"},
                                auth_headers("token-a"),
                            )
                        )
                    )

                    user_a_connectors = connectors_route(
                        FakeRequest({}, auth_headers("token-a"))
                    )
                    user_b_connectors = connectors_route(user_b)
                    user_b_task = task_route(user_b)
                    user_b_memory = asyncio.run(
                        message_route(
                            FakeRequest(
                                {"text": "memory search pineapple"},
                                auth_headers("token-b"),
                            )
                        )
                    )
                    user_b_projects = asyncio.run(
                        message_route(
                            FakeRequest(
                                {"text": "projects"},
                                auth_headers("token-b"),
                            )
                        )
                    )

        self.assertEqual(connected["status"], "connected")
        self.assertEqual(
            connector_status(user_a_connectors, "codex_cloud"),
            "connected",
        )
        self.assertEqual(
            connector_status(user_b_connectors, "codex_cloud"),
            "not_connected",
        )
        with patched_env(
            "BLOB_ENCRYPTION_KEY",
            "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
        ):
            self.assertEqual(
                runtime_for_user("user-a").connector_credentials("codex_cloud")["key"],
                "sk-user-a",
            )
            self.assertEqual(
                runtime_for_user("user-b").connector_credentials("codex_cloud"),
                {},
            )
        self.assertIsNone(user_b_task["task"])
        self.assertIn("No memory", user_b_memory["speech"])
        self.assertIn("Nothing in the project pile", user_b_projects["speech"])

    def test_cached_runtime_provider_preserves_http_message_history(self) -> None:
        hosted_mode = mock.patch.dict("os.environ", {"BLOB_MODE": "hosted"})
        hosted_mode.start()
        self.addCleanup(hosted_mode.stop)
        built: list[tuple[str | None, AssistantRuntime]] = []

        def build(user_id: str | None) -> AssistantRuntime:
            runtime = AssistantRuntime(
                reasoning_provider=CountingHttpReasoningProvider()
            )
            built.append((user_id, runtime))
            return runtime

        app = create_fastapi_app(
            create_app(runtime_for_user=cached_runtime_provider(build))
        )
        message_route = route_endpoint(app, "/v1/message")

        import server.auth.supabase as supabase

        original_client = supabase.SupabaseAuthClient
        supabase.SupabaseAuthClient = FakeSupabaseAuthClient
        self.addCleanup(
            lambda: setattr(supabase, "SupabaseAuthClient", original_client)
        )

        with patched_env("SUPABASE_URL", "https://project.supabase.co"):
            with patched_env("SUPABASE_PUBLISHABLE_KEY", "publishable"):
                first = asyncio.run(
                    message_route(
                        FakeRequest(
                            {"text": "help me plan"},
                            auth_headers("token-a"),
                        )
                    )
                )
                second = asyncio.run(
                    message_route(
                        FakeRequest(
                            {"text": "keep going"},
                            auth_headers("token-a"),
                        )
                    )
                )

        user_runtimes = [runtime for user_id, runtime in built if user_id == "user-a"]
        self.assertEqual(len(user_runtimes), 1)
        self.assertEqual(first["speech"], "HTTP answer 1.")
        self.assertEqual(second["speech"], "HTTP answer 2.")
        self.assertEqual(len(user_runtimes[0].history), 4)

    def test_connector_catalog_review_uses_verified_http_user_id(self) -> None:
        hosted_mode = mock.patch.dict("os.environ", {"BLOB_MODE": "hosted"})
        hosted_mode.start()
        self.addCleanup(hosted_mode.stop)
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)

        def runtime_for_user(user_id: str | None) -> AssistantRuntime:
            resolved_user_id = user_id or "local-terminal"
            UserRepository(connection).upsert(
                UserRecord(id=resolved_user_id, display_name=resolved_user_id)
            )
            return AssistantRuntime(
                connector_repository=ConnectorRepository(connection),
                connector_user_id=resolved_user_id,
            )

        app = create_fastapi_app(create_app(runtime_for_user=runtime_for_user))
        message_route = route_endpoint(app, "/v1/message")
        repository = ConnectorRepository(connection)

        import server.auth.supabase as supabase

        original_client = supabase.SupabaseAuthClient
        supabase.SupabaseAuthClient = FakeSupabaseAuthClient
        self.addCleanup(lambda: setattr(supabase, "SupabaseAuthClient", original_client))

        with patched_env("SUPABASE_URL", "https://project.supabase.co"):
            with patched_env("SUPABASE_PUBLISHABLE_KEY", "publishable"):
                with patched_env("BLOB_CONNECTOR_OPERATOR_USER_ID", "user-a"):
                    proposed = asyncio.run(
                        message_route(
                            FakeRequest(
                                {
                                    "text": (
                                        "connect app Linear "
                                        "docs=https://linear.app/docs "
                                        "category=issue auth=oauth actions=list_issues"
                                    )
                                },
                                auth_headers("token-b"),
                            )
                        )
                    )
                    denied = asyncio.run(
                        message_route(
                            FakeRequest(
                                {"text": "/connector approve linear"},
                                auth_headers("token-b"),
                            )
                        )
                    )
                    approved = asyncio.run(
                        message_route(
                            FakeRequest(
                                {"text": "/connector approve linear"},
                                auth_headers("token-a"),
                            )
                        )
                    )

        definition = repository.get_definition("linear")
        assert definition is not None
        self.assertIn("pending_review", proposed["speech"])
        self.assertIn("operator-only", denied["speech"])
        self.assertIn("linear is accepted", approved["speech"])
        self.assertEqual(definition.status, "accepted")

    def test_task_route_and_components_serialize_current_task(self) -> None:
        runtime, connection = runtime_with_task_repository()
        self.addCleanup(connection.close)
        app = create_fastapi_app(create_app(runtime=runtime))

        task_route = route_endpoint(app, "/v1/task")
        components_route = route_endpoint(app, "/v1/components")

        task_payload = task_route(FakeRequest({}))
        components_payload = components_route(FakeRequest({}))

        self.assertEqual(
            task_payload["task"]["objective"],
            "Build the desktop operator loop.",
        )
        self.assertEqual(task_payload["task"]["run_log"][0]["summary"], "Started.")
        self.assertEqual(task_payload["component"]["id"], "task.current")
        self.assertTrue(
            any(
                component["id"] == "task.current"
                and component["kind"] == "task"
                and component["fields"]["next_action"] == "Expose task state."
                for component in components_payload["components"]
            )
        )

    def test_audio_message_returns_optional_elevenlabs_audio_url(self) -> None:
        import server.connectors.codex_cloud as codex_cloud

        runtime, connection = runtime_with_elevenlabs_repository()
        self.addCleanup(connection.close)
        app = create_fastapi_app(create_app(runtime=runtime))
        audio_route = route_endpoint(app, "/v1/audio/message")
        reply_audio_route = route_endpoint(app, "/v1/audio/replies/{audio_id}")

        original_transcribe = codex_cloud.transcribe_audio_bytes
        codex_cloud.transcribe_audio_bytes = lambda *_args, **_kwargs: "hello Blob"
        self.addCleanup(lambda: setattr(codex_cloud, "transcribe_audio_bytes", original_transcribe))

        with patched_env("OPENAI_API_KEY", "sk-test"):
            payload = asyncio.run(audio_route(FakeFormRequest()))

        self.assertEqual(payload["transcript"], "hello Blob")
        self.assertEqual(payload["speech_audio"]["status"], "ready")
        self.assertEqual(payload["speech_audio"]["provider"], "elevenlabs")
        audio_url = payload["speech_audio"]["url"]
        self.assertTrue(str(audio_url).startswith("/v1/audio/replies/"))

        audio_id = str(audio_url).rsplit("/", 1)[-1]
        response = reply_audio_route(audio_id)
        self.assertEqual(response.body, b"mp3-bytes")
        self.assertEqual(response.media_type, "audio/mpeg")

    def test_audio_message_uses_local_stt_when_no_openai_key_exists(self) -> None:
        import server.reasoning.local_stt as local_stt

        runtime = AssistantRuntime(reasoning_provider=CountingHttpReasoningProvider())
        app = create_fastapi_app(create_app(runtime=runtime))
        audio_route = route_endpoint(app, "/v1/audio/message")

        original_available = local_stt.local_stt_available
        original_transcribe = local_stt.transcribe_audio_bytes_local
        local_stt.local_stt_available = lambda: True
        local_stt.transcribe_audio_bytes_local = (
            lambda audio_bytes, filename: "local hello"
        )
        self.addCleanup(lambda: setattr(local_stt, "local_stt_available", original_available))
        self.addCleanup(
            lambda: setattr(
                local_stt,
                "transcribe_audio_bytes_local",
                original_transcribe,
            )
        )

        with patched_env("OPENAI_API_KEY", None):
            payload = asyncio.run(audio_route(FakeFormRequest()))

        self.assertEqual(payload["transcript"], "local hello")
        self.assertEqual(payload["speech"], "HTTP answer 1.")

    def test_audio_message_falls_back_to_local_stt_when_openai_transcribe_fails(self) -> None:
        import server.connectors.codex_cloud as codex_cloud
        import server.reasoning.local_stt as local_stt

        runtime = AssistantRuntime(reasoning_provider=CountingHttpReasoningProvider())
        app = create_fastapi_app(create_app(runtime=runtime))
        audio_route = route_endpoint(app, "/v1/audio/message")
        openai_calls: list[str] = []
        local_calls: list[str] = []

        original_openai_transcribe = codex_cloud.transcribe_audio_bytes
        original_available = local_stt.local_stt_available
        original_local_transcribe = local_stt.transcribe_audio_bytes_local

        def failing_openai(audio_bytes: bytes, filename: str, api_key: str) -> str:
            openai_calls.append(api_key)
            raise RuntimeError("quota empty")

        def local_transcribe(audio_bytes: bytes, filename: str) -> str:
            local_calls.append(filename)
            return "rescued locally"

        codex_cloud.transcribe_audio_bytes = failing_openai
        local_stt.local_stt_available = lambda: True
        local_stt.transcribe_audio_bytes_local = local_transcribe
        self.addCleanup(
            lambda: setattr(
                codex_cloud,
                "transcribe_audio_bytes",
                original_openai_transcribe,
            )
        )
        self.addCleanup(lambda: setattr(local_stt, "local_stt_available", original_available))
        self.addCleanup(
            lambda: setattr(
                local_stt,
                "transcribe_audio_bytes_local",
                original_local_transcribe,
            )
        )

        with patched_env("OPENAI_API_KEY", "sk-test"):
            payload = asyncio.run(audio_route(FakeFormRequest()))

        self.assertEqual(openai_calls, ["sk-test"])
        self.assertEqual(local_calls, ["utterance.m4a"])
        self.assertEqual(payload["transcript"], "rescued locally")
        self.assertEqual(payload["speech"], "HTTP answer 1.")

    def test_speech_audio_provider_resolution_order(self) -> None:
        from server.assistant_api.http import speech_audio_provider

        with patched_env("BLOB_TTS_PROVIDER", "off"):
            self.assertIsNone(speech_audio_provider())
        with patched_env("BLOB_TTS_PROVIDER", "local"):
            self.assertEqual(speech_audio_provider(), "local_tts")
        with patched_env("BLOB_TTS_PROVIDER", "elevenlabs"):
            self.assertEqual(speech_audio_provider(), "elevenlabs")
        # No override and no piper installed in the test env: elevenlabs.
        with patched_env("BLOB_TTS_PROVIDER", None):
            with patched_env("BLOB_LOCAL_TTS_MODEL", None):
                self.assertEqual(speech_audio_provider(), "elevenlabs")

    def test_message_returns_local_tts_audio_when_provider_is_local(self) -> None:
        from server.connectors.local_tts import LocalTtsConnector

        registry = ServiceRegistry()
        registry.register(
            LocalTtsConnector(
                synthesizer=lambda text: (b"wav-bytes", "audio/wav"),
                availability=lambda: True,
            )
        )
        runtime = AssistantRuntime(
            service_registry=registry,
            reasoning_provider=CountingHttpReasoningProvider(),
        )
        app = create_fastapi_app(create_app(runtime=runtime))
        message_route = route_endpoint(app, "/v1/message")
        reply_audio_route = route_endpoint(app, "/v1/audio/replies/{audio_id}")

        with patched_env("BLOB_TTS_PROVIDER", "local"):
            payload = asyncio.run(message_route(FakeRequest({"text": "say something"})))

        speech_audio = payload["speech_audio"]
        self.assertEqual(speech_audio["status"], "ready")
        self.assertEqual(speech_audio["provider"], "local_tts")
        self.assertEqual(speech_audio["mime_type"], "audio/wav")

        audio_id = str(speech_audio["url"]).rsplit("/", 1)[-1]
        response = reply_audio_route(audio_id)
        self.assertEqual(response.body, b"wav-bytes")

    def test_message_speech_audio_disabled_when_provider_off(self) -> None:
        runtime = AssistantRuntime(reasoning_provider=CountingHttpReasoningProvider())
        app = create_fastapi_app(create_app(runtime=runtime))
        message_route = route_endpoint(app, "/v1/message")

        with patched_env("BLOB_TTS_PROVIDER", "off"):
            payload = asyncio.run(message_route(FakeRequest({"text": "quiet mode"})))

        self.assertEqual(payload["speech_audio"]["status"], "disabled")
        self.assertEqual(payload["speech_audio"]["provider"], "none")

    def test_audio_message_upload_problems_return_blob_shaped_errors(self) -> None:
        app = create_fastapi_app(create_app(runtime=AssistantRuntime()))
        audio_route = route_endpoint(app, "/v1/audio/message")

        broken = asyncio.run(audio_route(BrokenFormRequest()))
        self.assertEqual(broken["error"], "Audio upload parsing failed.")
        self.assertNotIn("private multipart detail", broken["error"])
        self.assertEqual(broken["face_state"], "error")
        self.assertTrue(broken["speech"])
        self.assertEqual(broken["transcript"], "")

        missing = asyncio.run(audio_route(EmptyFormRequest()))
        self.assertEqual(missing["error"], "audio field required")
        self.assertEqual(missing["face_state"], "confused")
        self.assertTrue(missing["speech"])

    def test_audio_message_without_key_or_local_stt_returns_truthful_error(self) -> None:
        import server.reasoning.local_stt as local_stt

        app = create_fastapi_app(create_app(runtime=AssistantRuntime()))
        audio_route = route_endpoint(app, "/v1/audio/message")

        original_available = local_stt.local_stt_available
        original_transcribe = local_stt.transcribe_audio_bytes_local
        local_stt.local_stt_available = lambda: False
        local_stt.transcribe_audio_bytes_local = (
            lambda _audio_bytes, _filename: (_ for _ in ()).throw(
                AssertionError("local STT should not run")
            )
        )
        self.addCleanup(lambda: setattr(local_stt, "local_stt_available", original_available))
        self.addCleanup(
            lambda: setattr(
                local_stt,
                "transcribe_audio_bytes_local",
                original_transcribe,
            )
        )

        with patched_env("OPENAI_API_KEY", None):
            payload = asyncio.run(audio_route(FakeFormRequest()))

        self.assertEqual(payload["error"], "No OpenAI key available for transcription")
        self.assertEqual(payload["transcript"], "")
        self.assertEqual(payload["face_state"], "concerned")
        self.assertEqual(payload["caption"], "Not connected")
        self.assertEqual(
            payload["speech"],
            (
                "Connect your OpenAI account first. Tap connect and paste "
                "the key in the connector prompt; I do not take keys in chat. Or "
                "install faster-whisper on the server for local transcription."
            ),
        )

    def test_audio_message_does_not_expose_openai_transcription_errors(self) -> None:
        import server.connectors.codex_cloud as codex_cloud
        import server.reasoning.local_stt as local_stt

        app = create_fastapi_app(create_app(runtime=AssistantRuntime()))
        audio_route = route_endpoint(app, "/v1/audio/message")

        with (
            mock.patch.object(
                codex_cloud,
                "transcribe_audio_bytes",
                side_effect=RuntimeError("private provider detail"),
            ),
            mock.patch.object(local_stt, "local_stt_available", return_value=False),
            patched_env("OPENAI_API_KEY", "sk-private-marker"),
        ):
            payload = asyncio.run(audio_route(FakeFormRequest()))

        self.assertEqual(payload["error"], "Transcription failed.")
        self.assertNotIn("private provider detail", str(payload))
        self.assertNotIn("sk-private-marker", str(payload))

    def test_audio_message_does_not_expose_local_transcription_errors(self) -> None:
        import server.reasoning.local_stt as local_stt

        app = create_fastapi_app(create_app(runtime=AssistantRuntime()))
        audio_route = route_endpoint(app, "/v1/audio/message")

        with (
            mock.patch.object(local_stt, "local_stt_available", return_value=True),
            mock.patch.object(
                local_stt,
                "transcribe_audio_bytes_local",
                side_effect=RuntimeError("private local detail"),
            ),
            patched_env("OPENAI_API_KEY", None),
        ):
            payload = asyncio.run(audio_route(FakeFormRequest()))

        self.assertEqual(payload["error"], "Transcription failed.")
        self.assertNotIn("private local detail", str(payload))

    def test_speech_audio_diagnostics_ignore_credential_derived_fields(self) -> None:
        import io
        from contextlib import redirect_stderr

        runtime, connection = runtime_with_elevenlabs_repository()
        self.addCleanup(connection.close)
        app = create_fastapi_app(create_app(runtime=runtime))
        message_route = route_endpoint(app, "/v1/message")
        stderr = io.StringIO()

        with redirect_stderr(stderr):
            payload = asyncio.run(message_route(FakeRequest({"text": "hello Blob"})))

        self.assertEqual(payload["speech_audio"]["status"], "ready")
        self.assertNotIn("private-key-fingerprint", stderr.getvalue())
        self.assertNotIn("private-voice-fingerprint", stderr.getvalue())

    def test_text_message_returns_optional_elevenlabs_audio_url(self) -> None:
        runtime, connection = runtime_with_elevenlabs_repository()
        self.addCleanup(connection.close)
        app = create_fastapi_app(create_app(runtime=runtime))
        message_route = route_endpoint(app, "/v1/message")

        payload = asyncio.run(message_route(FakeRequest({"text": "hello Blob"})))

        self.assertEqual(payload["speech_audio"]["status"], "ready")
        self.assertEqual(payload["speech_audio"]["provider"], "elevenlabs")
        self.assertTrue(str(payload["speech_audio"]["url"]).startswith("/v1/audio/replies/"))

    def test_idle_nudge_returns_assistant_response_contract(self) -> None:
        app = create_fastapi_app(create_app(runtime=AssistantRuntime()))
        nudge_route = route_endpoint(app, "/v1/nudge")

        payload = asyncio.run(nudge_route(FakeRequest({})))

        self.assertEqual(payload["face_state"], "listening")
        self.assertTrue(payload["speech"])
        self.assertIn("response_source", payload)

    def test_delivery_poll_drains_once_with_normal_response_contract(self) -> None:
        runtime, connection, scheduled_items = runtime_with_schedule_repositories()
        self.addCleanup(connection.close)
        application = create_app(runtime=runtime)
        due = datetime(2026, 7, 13, 9, 0, tzinfo=UTC)
        item = scheduled_items.create(
            user_id="user-1",
            kind="reminder",
            spec_text="Remind me to stretch.",
            schedule={"kind": "at", "at": due.isoformat()},
            timezone="Europe/Stockholm",
            next_fire_at=due,
            action={"type": "speak", "text": "Stretch."},
        )
        application.scheduler.tick(now=due)
        app = create_fastapi_app(application)
        deliveries_route = route_endpoint(app, "/v1/deliveries")

        first = deliveries_route(FakeRequest({}))
        second = deliveries_route(FakeRequest({}))

        self.assertEqual(len(first["deliveries"]), 1)
        self.assertEqual(first["deliveries"][0]["response"]["caption"], "Reminder")
        self.assertEqual(
            first["deliveries"][0]["response"]["response_source"],
            "server-schedule-delivery",
        )
        self.assertEqual(first["deliveries"][0]["scheduled_for"], due.isoformat())
        self.assertEqual(second["deliveries"], [])
        self.assertEqual(runtime.pending_delivery_repository.list_for_item(item.id)[0].delivery_status, "delivered")

    def test_nudge_poll_returns_waiting_delivery_as_primary_turn(self) -> None:
        runtime, connection, scheduled_items = runtime_with_schedule_repositories()
        self.addCleanup(connection.close)
        application = create_app(runtime=runtime)
        due = datetime(2026, 7, 13, 9, 0, tzinfo=UTC)
        scheduled_items.create(
            user_id="user-1",
            kind="reminder",
            spec_text="Remind me to stretch.",
            schedule={"kind": "at", "at": due.isoformat()},
            timezone="Europe/Stockholm",
            next_fire_at=due,
            action={"type": "speak", "text": "Stretch."},
        )
        application.scheduler.tick(now=due)
        app = create_fastapi_app(application)
        nudge_route = route_endpoint(app, "/v1/nudge")

        payload = asyncio.run(nudge_route(FakeRequest({})))

        self.assertEqual(payload["caption"], "Reminder")
        self.assertEqual(payload["response_source"], "server-schedule-delivery")
        self.assertEqual(len(payload["deliveries"]), 1)

    def test_message_poll_attaches_waiting_delivery_without_losing_reply(self) -> None:
        runtime, connection, scheduled_items = runtime_with_schedule_repositories()
        self.addCleanup(connection.close)
        application = create_app(runtime=runtime)
        due = datetime(2026, 7, 13, 9, 0, tzinfo=UTC)
        scheduled_items.create(
            user_id="user-1",
            kind="reminder",
            spec_text="Remind me to stretch.",
            schedule={"kind": "at", "at": due.isoformat()},
            timezone="Europe/Stockholm",
            next_fire_at=due,
            action={"type": "speak", "text": "Stretch."},
        )
        application.scheduler.tick(now=due)
        app = create_fastapi_app(application)
        message_route = route_endpoint(app, "/v1/message")

        payload = asyncio.run(message_route(FakeRequest({"text": "hello Blob"})))

        self.assertTrue(payload["speech"])
        self.assertNotEqual(payload["response_source"], "server-schedule-delivery")
        self.assertEqual(
            payload["deliveries"][0]["response"]["response_source"],
            "server-schedule-delivery",
        )

    def test_connected_websocket_gets_scheduler_delivery_event(self) -> None:
        runtime, connection, scheduled_items = runtime_with_schedule_repositories()
        self.addCleanup(connection.close)
        application = create_app(runtime=runtime)
        session = application.live_sessions.create(
            session_id="live-schedule",
            runtime_factory=lambda: runtime,
        )
        session.handle_client_event({"type": "session.wake"})
        due = datetime(2026, 7, 13, 9, 0, tzinfo=UTC)
        scheduled_items.create(
            user_id="user-1",
            kind="reminder",
            spec_text="Remind me to stretch.",
            schedule={"kind": "at", "at": due.isoformat()},
            timezone="Europe/Stockholm",
            next_fire_at=due,
            action={"type": "speak", "text": "Stretch."},
        )
        app = create_fastapi_app(application)
        stream_route = route_endpoint(app, "/v1/sessions/{session_id}/stream")

        async def exercise() -> list[dict[str, object]]:
            from fastapi import WebSocketDisconnect

            websocket = FakeWebSocket(WebSocketDisconnect)
            stream_task = asyncio.create_task(
                stream_route(websocket, "live-schedule")
            )
            await asyncio.wait_for(websocket.receive_started.wait(), timeout=1)

            tick = application.scheduler.tick(now=due)
            await application.delivery_notifier.publish(tick.ready_user_ids)
            await asyncio.wait_for(websocket.delivery_sent.wait(), timeout=1)
            websocket.disconnect()
            await asyncio.wait_for(stream_task, timeout=1)
            return websocket.sent

        events = asyncio.run(exercise())

        delivery_events = [
            event
            for event in events
            if event.get("type") == "assistant.response"
            and event.get("payload", {}).get("response_source")
            == "server-schedule-delivery"
        ]
        self.assertEqual(len(delivery_events), 1)
        self.assertIn("Stretch", delivery_events[0]["payload"]["speech"])

    def test_self_hosted_websocket_requires_and_accepts_owner_bearer(self) -> None:
        application = create_app(runtime=AssistantRuntime())
        application.live_sessions.create(
            session_id="self-hosted-live",
            user_id="owner-local",
        )
        app = create_fastapi_app(application)
        stream_route = route_endpoint(app, "/v1/sessions/{session_id}/stream")
        token = "owner-token-" + "x" * 32

        async def exercise() -> tuple[FakeWebSocket, FakeWebSocket]:
            from fastapi import WebSocketDisconnect

            rejected = FakeWebSocket(WebSocketDisconnect)
            await stream_route(rejected, "self-hosted-live")

            accepted = FakeWebSocket(
                WebSocketDisconnect,
                headers={"authorization": f"Bearer {token}"},
            )
            stream_task = asyncio.create_task(
                stream_route(accepted, "self-hosted-live")
            )
            await asyncio.wait_for(accepted.receive_started.wait(), timeout=1)
            accepted.disconnect()
            await asyncio.wait_for(stream_task, timeout=1)
            return rejected, accepted

        with mock.patch.dict(
            os.environ,
            {
                "BLOB_MODE": "self_hosted",
                "BLOB_SELF_HOSTED_TOKEN": token,
                "ASSISTANT_LOCAL_USER_ID": "owner-local",
            },
            clear=True,
        ):
            rejected, accepted = asyncio.run(exercise())

        self.assertEqual(rejected.close_code, 1008)
        self.assertFalse(rejected.accepted)
        self.assertTrue(accepted.accepted)

    def test_text_message_returns_structured_connect_need(self) -> None:
        runtime = AssistantRuntime()
        app = create_fastapi_app(create_app(runtime=runtime))
        message_route = route_endpoint(app, "/v1/message")

        payload = asyncio.run(message_route(FakeRequest({"text": "help me connect ChatGPT"})))

        self.assertEqual(payload["needs_connect"], "codex_cloud")

    def test_text_message_can_start_background_work_run(self) -> None:
        runtime = AssistantRuntime()
        app = create_fastapi_app(create_app(runtime=runtime))
        message_route = route_endpoint(app, "/v1/message")
        work_route = route_endpoint(app, "/v1/work/{run_id}")

        payload = asyncio.run(
            message_route(
                FakeRequest(
                    {
                        "text": "write code for a tiny debounce helper",
                        "background": True,
                    }
                )
            )
        )

        self.assertEqual(payload["face_state"], "working")
        self.assertIn(payload["work_run"]["status"], {"queued", "running", "succeeded"})
        run_id = payload["work_run"]["id"]

        final = wait_for_http_work_run(work_route, run_id)

        self.assertEqual(final["status"], "succeeded")
        self.assertIsNotNone(final["response"])
        self.assertTrue(final["response"]["speech"])

    def test_autopilot_start_is_never_double_wrapped_by_http_backgrounding(self) -> None:
        text = "keep improving yourself in the background while I'm away"

        self.assertFalse(should_start_background_work(text, {}))
        self.assertFalse(should_start_background_work(text, {"background": True}))

    def test_autopilot_http_start_acks_once_and_work_route_returns_progress(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_autopilot_backlog(root)
            runtime, connection = runtime_with_http_autopilot(root)
            self.addCleanup(connection.close)
            application = create_app(runtime=runtime)
            app = create_fastapi_app(application)
            message_route = route_endpoint(app, "/v1/message")
            work_route = route_endpoint(app, "/v1/work/{run_id}")

            payload = asyncio.run(
                message_route(
                    FakeRequest(
                        {
                            "text": "keep improving yourself while I'm away",
                            "background": True,
                        }
                    )
                )
            )
            self.assertNotIn("work_run", payload)
            self.assertEqual(payload["face_state"], "working")
            self.assertIn("Task: Render server-owned content", payload["content"])
            run_id = payload["content"].rsplit(" ", 1)[-1]
            self.assertIsNotNone(application.work_runs.wait(run_id, timeout=2))

            final = work_route(run_id, FakeRequest({}))

            self.assertEqual(final["status"], "succeeded")
            self.assertEqual(final["response"]["caption"], "Autopilot ran")
            progress = [
                event["message"]
                for event in final["events"]
                if event["type"] == "progress"
            ]
            self.assertTrue(progress[0].startswith("cycle started:"))
            self.assertTrue(progress[-1].startswith("cycle committed"))

    def test_work_route_exposes_cycle_progress_events(self) -> None:
        application = create_app(runtime=AssistantRuntime())
        app = create_fastapi_app(application)
        work_route = route_endpoint(app, "/v1/work/{run_id}")
        run = application.work_runs.start_with_progress(
            "autopilot proof",
            lambda emit: progress_work_response(emit),
        )
        self.assertIsNotNone(application.work_runs.wait(run.id, timeout=2))

        payload = work_route(run.id, FakeRequest({}))

        progress = [
            event["message"]
            for event in payload["events"]
            if event["type"] == "progress"
        ]
        self.assertEqual(
            progress,
            ["cycle started: proof", "cycle committed abc123: proof"],
        )

    def test_create_project_message_returns_direct_response(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)

        user_repository = UserRepository(connection)
        user_repository.upsert(UserRecord(id="user-1", display_name="O"))
        runtime = AssistantRuntime(
            project_repository=ProjectRepository(connection),
            project_note_repository=ProjectNoteRepository(connection),
            project_user_id="user-1",
            user_repository=user_repository,
        )
        app = create_fastapi_app(create_app(runtime=runtime))
        message_route = route_endpoint(app, "/v1/message")

        payload = asyncio.run(
            message_route(FakeRequest({"text": "create project demo"}))
        )

        self.assertNotIn("work_run", payload)
        self.assertEqual(payload["current_project"], "demo")
        self.assertEqual(payload["face_state"], "done")


class FakeRequest:
    """Minimal stand-in for a Starlette Request for direct endpoint calls."""

    def __init__(self, body: dict, headers: dict | None = None) -> None:
        self._body = body
        self.headers = headers or {}

    async def json(self) -> dict:
        return self._body


def progress_work_response(emit):  # type: ignore[no-untyped-def]
    emit("cycle started: proof")
    emit("cycle committed abc123: proof")
    return AssistantResponse(
        face_state=FaceState.DONE,
        caption="Done",
        speech="Autopilot proof finished.",
    )


class HttpAutopilotExecutor:
    def run_cycle(
        self,
        *,
        task: str,
        reason: str,
        packet: str,
        next_planned_task: str = "",
    ) -> CycleResult:
        return CycleResult(
            status="committed",
            task=task,
            reason=reason,
            files_changed=["docs/product/generated.md"],
            checks_run="check: passed",
            review_result="review approved",
            commit_hash="abc123",
            detail="task completed and committed",
            next_planned_task=next_planned_task,
        )


def write_autopilot_backlog(root: Path) -> None:
    (root / "docs/product").mkdir(parents=True)
    (root / "docs/saves").mkdir(parents=True)
    (root / "docs/checklist.md").write_text(
        "## Current Sprint\n\n- [ ] Render server-owned content.\n"
    )
    (root / "docs/product/roadmap.md").write_text("## Current Focus\n")
    (root / "docs/saves/current-handoff.md").write_text(
        "## Recent Message Log\n"
    )


def runtime_with_http_autopilot(root: Path) -> tuple[AssistantRuntime, sqlite3.Connection]:
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    initialize_database(connection)
    UserRepository(connection).upsert(UserRecord(id="owner-1", display_name="O"))
    runtime = AssistantRuntime(
        task_repository=TaskRepository(connection),
        task_user_id="owner-1",
        autopilot_activity_repository=AutopilotActivityRepository(connection),
        autopilot_activity_user_id="owner-1",
        autopilot_permission_repository=AutopilotPermissionRepository(connection),
        autopilot_permission_user_id="owner-1",
        autopilot_repo_root=str(root),
        autopilot_executor=HttpAutopilotExecutor(),
    )
    return runtime, connection


class FakeWebSocket:
    def __init__(
        self,
        disconnect_error,  # type: ignore[no-untyped-def]
        *,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.disconnect_error = disconnect_error
        self.headers = headers or {}
        self.incoming: asyncio.Queue[object] = asyncio.Queue()
        self.receive_started = asyncio.Event()
        self.delivery_sent = asyncio.Event()
        self.sent: list[dict[str, object]] = []
        self.accepted = False
        self.close_code: int | None = None

    async def accept(self) -> None:
        self.accepted = True

    async def send_json(self, payload: dict[str, object]) -> None:
        self.sent.append(payload)
        event_payload = payload.get("payload")
        if (
            payload.get("type") == "assistant.response"
            and isinstance(event_payload, dict)
            and event_payload.get("response_source") == "server-schedule-delivery"
        ):
            self.delivery_sent.set()

    async def receive_json(self):  # type: ignore[no-untyped-def]
        self.receive_started.set()
        value = await self.incoming.get()
        if value is self:
            raise self.disconnect_error()
        return value

    async def close(self, code: int) -> None:
        self.close_code = code

    def disconnect(self) -> None:
        self.incoming.put_nowait(self)


class FakeUploadFile:
    filename = "utterance.m4a"

    async def read(self) -> bytes:
        return b"audio-bytes"


class FakeFormRequest:
    headers: dict[str, str] = {}

    async def form(self) -> dict[str, object]:
        return {"audio": FakeUploadFile()}


class BrokenFormRequest:
    headers: dict[str, str] = {}

    async def form(self) -> dict[str, object]:
        raise RuntimeError("private multipart detail")


class EmptyFormRequest:
    headers: dict[str, str] = {}

    async def form(self) -> dict[str, object]:
        return {"audio": "not-a-file"}


class CountingHttpReasoningProvider:
    name = "http-counting"

    def __init__(self) -> None:
        self.requests: list[ReasoningRequest] = []

    def generate(self, request: ReasoningRequest) -> ReasoningResponse:
        self.requests.append(request)
        return ReasoningResponse(speech=f"HTTP answer {len(self.requests)}.")


class FakeSupabaseAuthClient:
    def __init__(self, *_args, **_kwargs) -> None:  # type: ignore[no-untyped-def]
        pass

    def verify_token(self, token: str) -> SupabaseUser:
        users = {
            "token-a": SupabaseUser(id="user-a", email="a@example.com"),
            "token-b": SupabaseUser(id="user-b", email="b@example.com"),
        }
        if token not in users:
            raise RuntimeError("bad token")
        return users[token]


def route_endpoint(app, path):  # type: ignore[no-untyped-def]
    for route in app.routes:
        if getattr(route, "path", None) == path:
            return route.endpoint
    raise AssertionError(f"No route registered for {path}")


def wait_for_http_work_run(work_route, run_id: str):  # type: ignore[no-untyped-def]
    deadline = time.time() + 2
    while time.time() < deadline:
        payload = work_route(run_id, FakeRequest({}))
        if payload["status"] in {"succeeded", "failed"}:
            return payload
        time.sleep(0.01)
    raise AssertionError("Background work run did not finish.")


def auth_headers(token: str) -> dict[str, str]:
    return {"authorization": f"Bearer {token}"}


def connector_status(payload: dict[str, object], connector_name: str) -> str:
    connectors = payload["connectors"]
    assert isinstance(connectors, list)
    for connector in connectors:
        if connector["name"] == connector_name:
            return str(connector["status"])
    raise AssertionError(f"No connector named {connector_name}")


def runtime_with_connector_repository() -> tuple[AssistantRuntime, sqlite3.Connection]:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    initialize_database(connection)

    UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
    connector_repository = ConnectorRepository(connection)

    registry = ServiceRegistry()
    registry.register(FakeSearchConnector())
    connector_repository.seed_from_registry(registry)

    return (
        AssistantRuntime(
            service_registry=registry,
            connector_repository=connector_repository,
            connector_user_id="user-1",
            user_repository=UserRepository(connection),
            project_repository=ProjectRepository(connection),
            project_note_repository=ProjectNoteRepository(connection),
            project_user_id="user-1",
        ),
        connection,
    )


def runtime_with_task_repository() -> tuple[AssistantRuntime, sqlite3.Connection]:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    initialize_database(connection)

    UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
    task_repository = TaskRepository(connection)
    task = task_repository.create_current(
        user_id="user-1",
        objective="Build the desktop operator loop.",
        scope="apps/desktop direction",
        next_action="Expose task state.",
        budget="one hour",
    )
    task_repository.add_run_entry(task_id=task.id, summary="Started.")

    return (
        AssistantRuntime(
            task_repository=task_repository,
            task_user_id="user-1",
        ),
        connection,
    )


def runtime_with_schedule_repositories() -> tuple[
    AssistantRuntime,
    sqlite3.Connection,
    ScheduledItemRepository,
]:
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    initialize_database(connection)

    UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
    scheduled_items = ScheduledItemRepository(connection)
    pending_deliveries = PendingDeliveryRepository(
        connection,
        lock=scheduled_items.lock,
    )
    runtime = AssistantRuntime(
        scheduled_item_repository=scheduled_items,
        pending_delivery_repository=pending_deliveries,
        schedule_user_id="user-1",
        schedule_timezone="Europe/Stockholm",
    )
    return runtime, connection, scheduled_items


def runtime_with_elevenlabs_repository() -> tuple[AssistantRuntime, sqlite3.Connection]:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    initialize_database(connection)

    UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
    connector_repository = ConnectorRepository(connection)

    registry = ServiceRegistry()
    registry.register(FakeElevenLabsConnector())
    connector_repository.seed_from_registry(registry)

    return (
        AssistantRuntime(
            service_registry=registry,
            connector_repository=connector_repository,
            connector_user_id="user-1",
        ),
        connection,
    )


class FakeSearchConnector:
    name = "web_search"
    actions = (
        ServiceAction(
            "search_pages",
            "Search pages.",
        ),
    )

    def run(self, request: ServiceRequest) -> ServiceResult:
        return ServiceResult("ok")


class FakeElevenLabsConnector:
    name = "elevenlabs"
    actions = (
        ServiceAction(
            "synthesize_speech",
            "Generate speech.",
        ),
    )

    def run(self, request: ServiceRequest) -> ServiceResult:
        return ServiceResult(
            "ok",
            data={
                "audio_bytes": b"mp3-bytes",
                "mime_type": "audio/mpeg",
                "model_id": "test-model",
                "api_key_fingerprint": "private-key-fingerprint",
                "voice_fingerprint": "private-voice-fingerprint",
            },
        )


class patched_env:
    def __init__(self, key: str, value: str | None) -> None:
        self.key = key
        self.value = value
        self.previous: str | None = None

    def __enter__(self) -> None:
        import os

        self.previous = os.environ.get(self.key)
        if self.value is None:
            os.environ.pop(self.key, None)
        else:
            os.environ[self.key] = self.value

    def __exit__(self, *args):  # type: ignore[no-untyped-def]
        import os

        if self.previous is None:
            os.environ.pop(self.key, None)
        else:
            os.environ[self.key] = self.previous
        return None


if __name__ == "__main__":
    unittest.main()
