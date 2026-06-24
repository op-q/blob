import json
import unittest
import urllib.parse

from server.connectors.calendar import GoogleCalendarConnector
from server.connectors.services import ServiceRequest, ServiceResultStatus


class CalendarConnectorTests(unittest.TestCase):
    def test_missing_token_fails_closed(self) -> None:
        connector = GoogleCalendarConnector(access_token="", opener=ExplodingOpener())

        result = connector.run(
            ServiceRequest(service_name="calendar", action_name="list_events")
        )

        self.assertEqual(result.status, ServiceResultStatus.NEEDS_CONFIG)
        self.assertEqual(result.data["configured"], False)
        self.assertIn("not configured", result.summary)

    def test_list_events_calls_google_calendar_and_parses_events(self) -> None:
        opener = CapturingOpener(
            {
                "items": [
                    {
                        "id": "event-1",
                        "summary": "Planning",
                        "start": {"dateTime": "2026-06-24T12:00:00+02:00"},
                        "end": {"dateTime": "2026-06-24T12:30:00+02:00"},
                        "htmlLink": "https://calendar.google.com/event",
                    }
                ]
            }
        )
        connector = GoogleCalendarConnector(access_token="token", opener=opener)

        result = connector.run(
            ServiceRequest(
                service_name="calendar",
                action_name="list_events",
                parameters={"calendar_id": "primary", "max_results": 5},
            )
        )

        self.assertEqual(result.status, ServiceResultStatus.SUCCESS)
        self.assertEqual(result.data["events"][0]["id"], "event-1")
        self.assertEqual(opener.request.get_header("Authorization"), "Bearer token")
        parsed_url = urllib.parse.urlparse(opener.request.full_url)
        self.assertEqual(parsed_url.path, "/calendar/v3/calendars/primary/events")
        query = urllib.parse.parse_qs(parsed_url.query)
        self.assertEqual(query["maxResults"], ["5"])

    def test_create_event_requires_summary_start_and_end(self) -> None:
        connector = GoogleCalendarConnector(access_token="token", opener=ExplodingOpener())

        result = connector.run(
            ServiceRequest(
                service_name="calendar",
                action_name="create_event",
                parameters={"summary": "Planning"},
                approved=True,
            )
        )

        self.assertEqual(result.status, ServiceResultStatus.MISSING_INPUT)
        self.assertIn("start", result.summary)
        self.assertIn("end", result.summary)

    def test_create_event_posts_google_event_body(self) -> None:
        opener = CapturingOpener(
            {
                "id": "event-2",
                "summary": "Planning",
                "start": {"dateTime": "2026-06-24T12:00:00+02:00"},
                "end": {"dateTime": "2026-06-24T12:30:00+02:00"},
            }
        )
        connector = GoogleCalendarConnector(access_token="token", opener=opener)

        result = connector.run(
            ServiceRequest(
                service_name="calendar",
                action_name="create_event",
                parameters={
                    "summary": "Planning",
                    "start": "2026-06-24T12:00:00+02:00",
                    "end": "2026-06-24T12:30:00+02:00",
                },
                approved=True,
            )
        )

        self.assertEqual(result.data["event"]["id"], "event-2")
        self.assertEqual(opener.request.get_method(), "POST")
        self.assertEqual(
            json.loads(opener.body.decode("utf-8")),
            {
                "summary": "Planning",
                "start": {"dateTime": "2026-06-24T12:00:00+02:00"},
                "end": {"dateTime": "2026-06-24T12:30:00+02:00"},
            },
        )


class FakeHTTPResponse:
    def __init__(self, payload: dict[str, object], status: int = 200) -> None:
        self.payload = payload
        self.status = status

    def __enter__(self):  # type: ignore[no-untyped-def]
        return self

    def __exit__(self, *args):  # type: ignore[no-untyped-def]
        return None

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")


class CapturingOpener:
    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = payload
        self.request = None
        self.timeout = None
        self.body = b""

    def __call__(self, request, timeout):  # type: ignore[no-untyped-def]
        self.request = request
        self.timeout = timeout
        self.body = request.data or b""
        return FakeHTTPResponse(self.payload)


class ExplodingOpener:
    def __call__(self, request, timeout):  # type: ignore[no-untyped-def]
        raise AssertionError("opener should not be called")


if __name__ == "__main__":
    unittest.main()
