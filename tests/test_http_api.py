import asyncio
import time
import unittest
import importlib.util
import sqlite3

from server.assistant_api.app import create_app
from server.assistant_api.http import assistant_response_to_dict, create_fastapi_app
from server.assistant_api.runtime import AssistantRuntime
from server.assistant_api.session import AssistantResponse, FaceState
from server.connectors.services import (
    ServiceAction,
    ServiceRegistry,
    ServiceRequest,
    ServiceResult,
)
from server.storage import (
    ConnectorRepository,
    TaskRepository,
    UserRecord,
    UserRepository,
    initialize_database,
)


@unittest.skipUnless(importlib.util.find_spec("fastapi"), "FastAPI is optional")
class HttpApiTests(unittest.TestCase):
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

    def test_health_route_serializes_server_owned_status(self) -> None:
        app = create_fastapi_app(create_app(runtime=AssistantRuntime()))
        route = route_endpoint(app, "/health")

        payload = route()

        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["name"], "assistant-api")
        self.assertIn("reasoning_provider", payload)
        self.assertIn("elevenlabs_configured", payload)
        self.assertIn("elevenlabs_key_fingerprint", payload)
        self.assertIn("elevenlabs_voice_fingerprint", payload)

    def test_session_route_serializes_opening_live_events(self) -> None:
        app = create_fastapi_app(create_app(runtime=AssistantRuntime()))
        route = route_endpoint(app, "/v1/sessions")

        payload = route()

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

        before = list_route()
        connected = asyncio.run(connect_route("web_search", FakeRequest({})))
        after_connect = list_route()
        disconnected = disconnect_route("web_search")
        after_disconnect = list_route()

        self.assertEqual(before["connectors"][0]["status"], "not_connected")
        self.assertEqual(connected["status"], "connected")
        self.assertEqual(connected["response"]["face_state"], "done")
        self.assertEqual(after_connect["connectors"][0]["status"], "connected")
        self.assertEqual(disconnected["status"], "not_connected")
        self.assertEqual(after_disconnect["connectors"][0]["status"], "not_connected")

    def test_task_route_and_components_serialize_current_task(self) -> None:
        runtime, connection = runtime_with_task_repository()
        self.addCleanup(connection.close)
        app = create_fastapi_app(create_app(runtime=runtime))

        task_route = route_endpoint(app, "/v1/task")
        components_route = route_endpoint(app, "/v1/components")

        task_payload = task_route()
        components_payload = components_route()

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

    def test_text_message_returns_optional_elevenlabs_audio_url(self) -> None:
        runtime, connection = runtime_with_elevenlabs_repository()
        self.addCleanup(connection.close)
        app = create_fastapi_app(create_app(runtime=runtime))
        message_route = route_endpoint(app, "/v1/message")

        payload = asyncio.run(message_route({"text": "hello Blob"}))

        self.assertEqual(payload["speech_audio"]["status"], "ready")
        self.assertEqual(payload["speech_audio"]["provider"], "elevenlabs")
        self.assertTrue(str(payload["speech_audio"]["url"]).startswith("/v1/audio/replies/"))

    def test_idle_nudge_returns_assistant_response_contract(self) -> None:
        app = create_fastapi_app(create_app(runtime=AssistantRuntime()))
        nudge_route = route_endpoint(app, "/v1/nudge")

        payload = asyncio.run(nudge_route())

        self.assertEqual(payload["face_state"], "listening")
        self.assertTrue(payload["speech"])
        self.assertIn("response_source", payload)

    def test_text_message_returns_structured_connect_need(self) -> None:
        runtime = AssistantRuntime()
        app = create_fastapi_app(create_app(runtime=runtime))
        message_route = route_endpoint(app, "/v1/message")

        payload = asyncio.run(message_route({"text": "help me connect ChatGPT"}))

        self.assertEqual(payload["needs_connect"], "codex_cloud")

    def test_text_message_can_start_background_work_run(self) -> None:
        runtime = AssistantRuntime()
        app = create_fastapi_app(create_app(runtime=runtime))
        message_route = route_endpoint(app, "/v1/message")
        work_route = route_endpoint(app, "/v1/work/{run_id}")

        payload = asyncio.run(
            message_route({"text": "write code for a tiny debounce helper", "background": True})
        )

        self.assertEqual(payload["face_state"], "working")
        self.assertIn(payload["work_run"]["status"], {"queued", "running", "succeeded"})
        run_id = payload["work_run"]["id"]

        final = wait_for_http_work_run(work_route, run_id)

        self.assertEqual(final["status"], "succeeded")
        self.assertIsNotNone(final["response"])
        self.assertTrue(final["response"]["speech"])


class FakeRequest:
    """Minimal stand-in for a Starlette Request for direct endpoint calls."""

    def __init__(self, body: dict, headers: dict | None = None) -> None:
        self._body = body
        self.headers = headers or {}

    async def json(self) -> dict:
        return self._body


class FakeUploadFile:
    filename = "utterance.m4a"

    async def read(self) -> bytes:
        return b"audio-bytes"


class FakeFormRequest:
    async def form(self) -> dict[str, object]:
        return {"audio": FakeUploadFile()}


def route_endpoint(app, path):  # type: ignore[no-untyped-def]
    for route in app.routes:
        if getattr(route, "path", None) == path:
            return route.endpoint
    raise AssertionError(f"No route registered for {path}")


def wait_for_http_work_run(work_route, run_id: str):  # type: ignore[no-untyped-def]
    deadline = time.time() + 2
    while time.time() < deadline:
        payload = work_route(run_id)
        if payload["status"] in {"succeeded", "failed"}:
            return payload
        time.sleep(0.01)
    raise AssertionError("Background work run did not finish.")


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
            },
        )


class patched_env:
    def __init__(self, key: str, value: str) -> None:
        self.key = key
        self.value = value
        self.previous: str | None = None

    def __enter__(self) -> None:
        import os

        self.previous = os.environ.get(self.key)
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
