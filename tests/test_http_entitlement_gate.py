import asyncio
import importlib.util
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

    def test_authed_caller_without_database_url_is_open(self) -> None:
        with mock.patch.dict("os.environ", {}, clear=False):
            import os

            os.environ.pop("DATABASE_URL", None)
            self.assertTrue(
                http_module._caller_is_entitled(CallerContext(user_id="u-1"))
            )


class _ExplodingRuntime:
    """Stand-in runtime that fails if the gate ever lets a turn through."""

    def respond(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("runtime.respond must not run for a locked caller")


if __name__ == "__main__":
    unittest.main()
