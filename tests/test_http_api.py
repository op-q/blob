import unittest
import importlib.util

from server.assistant_api.app import create_app
from server.assistant_api.http import create_fastapi_app
from server.assistant_api.runtime import AssistantRuntime


@unittest.skipUnless(importlib.util.find_spec("fastapi"), "FastAPI is optional")
class HttpApiTests(unittest.TestCase):
    def test_health_route_serializes_server_owned_status(self) -> None:
        app = create_fastapi_app(create_app(runtime=AssistantRuntime()))
        route = route_endpoint(app, "/health")

        payload = route()

        self.assertEqual(payload, {"status": "ok", "name": "assistant-api"})

    def test_session_route_serializes_opening_live_events(self) -> None:
        app = create_fastapi_app(create_app(runtime=AssistantRuntime()))
        route = route_endpoint(app, "/v1/sessions")

        payload = route()

        self.assertIn("session_id", payload)
        self.assertEqual(payload["events"][0]["type"], "session.created")
        self.assertEqual(payload["events"][0]["payload"]["mic_open"], False)


def route_endpoint(app, path):  # type: ignore[no-untyped-def]
    for route in app.routes:
        if getattr(route, "path", None) == path:
            return route.endpoint
    raise AssertionError(f"No route registered for {path}")


if __name__ == "__main__":
    unittest.main()
