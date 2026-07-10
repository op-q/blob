import asyncio
import importlib.util
import json
import os
import unittest
from unittest import mock

from server.assistant_api import http as http_module
from server.assistant_api.app import create_app
from server.assistant_api.http import CallerContext, create_fastapi_app
from server.assistant_api.personality import DEFAULT_VOICE_PROFILE
from server.assistant_api.runtime import AssistantRuntime


class FakeRequest:
    def __init__(self, body: dict, headers: dict | None = None) -> None:
        self._body = body
        self.headers = headers or {}

    async def json(self) -> dict:
        return self._body

    async def form(self) -> dict:
        raise AssertionError("locked audio must be rejected before upload parsing")


def route_endpoint(app, path):  # type: ignore[no-untyped-def]
    for route in app.routes:
        if getattr(route, "path", None) == path:
            return route.endpoint
    raise AssertionError(f"No route registered for {path}")


@unittest.skipUnless(importlib.util.find_spec("fastapi"), "FastAPI is optional")
class MessageGateTests(unittest.TestCase):
    def test_locked_caller_gets_sleeping_wave_away_and_runtime_is_skipped(self) -> None:
        app = create_fastapi_app(create_app(runtime=_ExplodingRuntime()))
        send = route_endpoint(app, "/v1/message")

        with mock.patch.object(
            http_module,
            "_caller_from_request_if_configured",
            return_value=CallerContext(user_id="u-locked", email="a@b.c"),
        ), mock.patch.object(http_module, "_caller_is_entitled", return_value=False):
            payload = asyncio.run(send(FakeRequest({"text": "hey blob"})))

        # Runtime never ran (it would have raised); the gate answered instead.
        self.assertEqual(payload["face_state"], "sleeping")
        self.assertEqual(payload["speech"], DEFAULT_VOICE_PROFILE.locked_sleep_line)
        self.assertEqual(payload["user_id"], "u-locked")
        self.assertEqual(payload["response_source"], "server-access-gate")

    def test_locked_caller_cannot_use_audio_or_nudge_routes(self) -> None:
        app = create_fastapi_app(create_app(runtime=_ExplodingRuntime()))
        audio = route_endpoint(app, "/v1/audio/message")
        nudge = route_endpoint(app, "/v1/nudge")

        with mock.patch.object(
            http_module,
            "_caller_from_request_if_configured",
            return_value=CallerContext(user_id="u-locked", email="a@b.c"),
        ), mock.patch.object(http_module, "_caller_is_entitled", return_value=False):
            audio_payload = asyncio.run(audio(FakeRequest({})))
            nudge_payload = asyncio.run(nudge(FakeRequest({})))

        self.assertEqual(audio_payload["face_state"], "sleeping")
        self.assertEqual(audio_payload["transcript"], "")
        self.assertEqual(audio_payload["response_source"], "server-access-gate")
        self.assertEqual(nudge_payload["face_state"], "sleeping")
        self.assertEqual(nudge_payload["response_source"], "server-access-gate")

    def test_locked_caller_gets_structured_402_for_live_and_connector_routes(self) -> None:
        app = create_fastapi_app(create_app(runtime=_ExplodingRuntime()))
        create_session = route_endpoint(app, "/v1/sessions")
        connect = route_endpoint(app, "/v1/connectors/{connector_name}/connect")

        with mock.patch.object(
            http_module,
            "_caller_from_request_if_configured",
            return_value=CallerContext(user_id="u-locked", email="a@b.c"),
        ), mock.patch.object(http_module, "_caller_is_entitled", return_value=False):
            session_response = create_session(FakeRequest({}))
            connect_response = asyncio.run(connect("github", FakeRequest({"key": "x"})))

        for response in (session_response, connect_response):
            self.assertEqual(response.status_code, 402)
            payload = json.loads(response.body)
            self.assertEqual(payload["face_state"], "sleeping")
            self.assertEqual(payload["response_source"], "server-access-gate")

    def test_entitled_caller_passes_through_to_runtime(self) -> None:
        app = create_fastapi_app(create_app(runtime=AssistantRuntime()))
        send = route_endpoint(app, "/v1/message")

        with mock.patch.object(
            http_module,
            "_caller_from_request_if_configured",
            return_value=CallerContext(user_id="u-ok", email="a@b.c"),
        ), mock.patch.object(http_module, "_caller_is_entitled", return_value=True):
            payload = asyncio.run(send(FakeRequest({"text": "hey blob"})))

        # A normal turn: not the forced-sleep line.
        self.assertNotEqual(payload["speech"], DEFAULT_VOICE_PROFILE.locked_sleep_line)

    def test_anonymous_local_caller_is_never_gated(self) -> None:
        # No auth configured -> caller.user_id is None -> _caller_is_entitled is
        # True without touching any database.
        self.assertTrue(http_module._caller_is_entitled(CallerContext(user_id=None)))

    def test_authed_caller_without_database_url_fails_closed(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DATABASE_URL", None)
            self.assertFalse(
                http_module._caller_is_entitled(CallerContext(user_id="u-1"))
            )

    def test_authed_caller_fails_closed_when_entitlement_read_breaks(self) -> None:
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://db"}), mock.patch(
            "server.storage.postgres.connect_postgres",
            side_effect=RuntimeError("database unavailable"),
        ):
            self.assertFalse(
                http_module._caller_is_entitled(CallerContext(user_id="u-1"))
            )

    def test_locked_live_event_closes_the_microphone(self) -> None:
        response = http_module._sleeping_wave_away_response(
            CallerContext(user_id="u-locked")
        )

        event = http_module._access_gate_live_event(response, "session-1").to_dict()

        self.assertEqual(event["type"], "assistant.response")
        self.assertEqual(event["payload"]["face_state"], "sleeping")
        self.assertEqual(event["payload"]["mic_open"], False)
        self.assertEqual(event["payload"]["response_source"], "server-access-gate")

    def test_queued_work_rechecks_access_before_runtime_execution(self) -> None:
        caller = CallerContext(user_id="u-locked")

        with mock.patch.object(http_module, "_caller_is_entitled", return_value=False):
            response = http_module._respond_if_entitled(
                caller,
                _ExplodingRuntime(),
                http_module.TerminalMessage(text="write code"),
            )

        self.assertEqual(response.face_state.value, "sleeping")
        self.assertEqual(response.response_source, "server-access-gate")


class _ExplodingRuntime:
    """Stand-in runtime that fails if the gate ever lets a turn through."""

    def respond(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("runtime.respond must not run for a locked caller")


if __name__ == "__main__":
    unittest.main()
