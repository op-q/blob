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

    def test_local_mode_keeps_http_auth_dormant_even_if_hosted_env_exists(self) -> None:
        request = FakeRequest(
            {},
            headers={"authorization": "Bearer should-not-be-read"},
        )
        with mock.patch.dict(
            os.environ,
            {
                "BLOB_MODE": "local",
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_PUBLISHABLE_KEY": "public-key",
                "DATABASE_URL": "postgresql://example",
            },
            clear=True,
        ), mock.patch(
            "server.auth.supabase.SupabaseAuthClient",
        ) as auth_client:
            caller = http_module._caller_from_request_if_configured(request)
        self.assertIsNone(caller.user_id)
        auth_client.assert_not_called()

    def test_self_hosted_mode_requires_a_configured_owner_token(self) -> None:
        from fastapi import HTTPException

        request = FakeRequest({}, headers={"authorization": "Bearer anything"})
        with mock.patch.dict(
            os.environ,
            {"BLOB_MODE": "self_hosted"},
            clear=True,
        ):
            with self.assertRaises(HTTPException) as raised:
                http_module._caller_from_request_if_configured(request)
        self.assertEqual(raised.exception.status_code, 503)
        self.assertIn("BLOB_SELF_HOSTED_TOKEN", raised.exception.detail)

    def test_self_hosted_mode_rejects_wrong_token(self) -> None:
        from fastapi import HTTPException

        request = FakeRequest({}, headers={"authorization": "Bearer wrong"})
        with mock.patch.dict(
            os.environ,
            {
                "BLOB_MODE": "self_hosted",
                "BLOB_SELF_HOSTED_TOKEN": "correct-token-" + "x" * 32,
            },
            clear=True,
        ):
            with self.assertRaises(HTTPException) as raised:
                http_module._caller_from_request_if_configured(request)
        self.assertEqual(raised.exception.status_code, 401)
        self.assertIn("rejected", raised.exception.detail)

    def test_self_hosted_mode_rejects_missing_caller_bearer(self) -> None:
        from fastapi import HTTPException

        with mock.patch.dict(
            os.environ,
            {
                "BLOB_MODE": "self_hosted",
                "BLOB_SELF_HOSTED_TOKEN": "x" * 32,
            },
            clear=True,
        ):
            with self.assertRaises(HTTPException) as raised:
                http_module._caller_from_request_if_configured(FakeRequest({}))
        self.assertEqual(raised.exception.status_code, 401)
        self.assertIn("required", raised.exception.detail)

    def test_self_hosted_mode_accepts_owner_token_without_supabase(self) -> None:
        token = "owner-token-" + "x" * 32
        request = FakeRequest({}, headers={"authorization": f"Bearer {token}"})
        with mock.patch.dict(
            os.environ,
            {
                "BLOB_MODE": "self_hosted",
                "BLOB_SELF_HOSTED_TOKEN": token,
                "ASSISTANT_LOCAL_USER_ID": "owner-local",
                "SUPABASE_URL": "https://must-not-be-used.supabase.co",
                "SUPABASE_PUBLISHABLE_KEY": "must-not-be-used",
                "DATABASE_URL": "postgresql://must-not-be-used",
            },
            clear=True,
        ), mock.patch(
            "server.auth.supabase.SupabaseAuthClient",
        ) as auth_client, mock.patch(
            "server.storage.postgres.connect_postgres",
        ) as connect_postgres:
            caller = http_module._caller_from_request_if_configured(request)
            entitled = http_module._caller_is_entitled(caller)
        self.assertEqual(caller.user_id, "owner-local")
        self.assertTrue(entitled)
        auth_client.assert_not_called()
        connect_postgres.assert_not_called()

    def test_hosted_mode_fails_closed_when_supabase_auth_is_missing(self) -> None:
        from fastapi import HTTPException

        with mock.patch.dict(
            os.environ,
            {"BLOB_MODE": "hosted"},
            clear=True,
        ):
            with self.assertRaises(HTTPException) as raised:
                http_module._caller_from_request_if_configured(FakeRequest({}))
        self.assertEqual(raised.exception.status_code, 503)
        self.assertIn("SUPABASE_URL", raised.exception.detail)

    def test_authed_caller_without_database_url_fails_closed(self) -> None:
        with mock.patch.dict(os.environ, {"BLOB_MODE": "hosted"}, clear=False):
            os.environ.pop("DATABASE_URL", None)
            self.assertFalse(
                http_module._caller_is_entitled(CallerContext(user_id="u-1"))
            )

    def test_authed_caller_fails_closed_when_entitlement_read_breaks(self) -> None:
        with mock.patch.dict(
            os.environ,
            {
                "BLOB_MODE": "hosted",
                "DATABASE_URL": "postgresql://db",
            },
        ), mock.patch(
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
