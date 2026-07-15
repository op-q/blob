from __future__ import annotations

import json
import sqlite3
import unittest

from server.assistant_api.briefing import briefing_inputs_from_context, is_briefing_request
from server.assistant_api.app import create_app
from server.assistant_api.runtime import AssistantRuntime
from server.assistant_api.session import AssistantSession, TerminalMessage
from server.connectors.services import (
    ServiceAction,
    ServiceRegistry,
    ServiceRequest,
    ServiceResult,
)
from server.reasoning.models import ReasoningRequest, ReasoningResponse
from server.storage import (
    ConnectorRepository,
    ProjectNoteRepository,
    ProjectRepository,
    UserRecord,
    UserRepository,
    initialize_database,
)


class FixedCurationProvider:
    name = "curation-test"

    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = payload
        self.requests: list[ReasoningRequest] = []

    def generate(self, request: ReasoningRequest) -> ReasoningResponse:
        self.requests.append(request)
        return ReasoningResponse(speech=json.dumps(self.payload))


class RecordingConnector:
    def __init__(self, name: str, action: str, result: ServiceResult) -> None:
        self.name = name
        self.actions = (ServiceAction(name=action, description=f"Read {name}."),)
        self.result = result
        self.requests: list[ServiceRequest] = []

    def run(self, request: ServiceRequest) -> ServiceResult:
        self.requests.append(request)
        return self.result


class BriefingTests(unittest.TestCase):
    def test_deterministic_intent_accepts_close_variants_only(self) -> None:
        for text in (
            "give me my briefing",
            "show me the morning briefing",
            "give me briefing",
            "my briefing",
            "what's in my briefing?",
        ):
            with self.subTest(text=text):
                self.assertTrue(is_briefing_request(text))

        for text in ("schedule a briefing", "brief me on this code", "briefing docs"):
            with self.subTest(text=text):
                self.assertFalse(is_briefing_request(text))

    def test_profile_context_extracts_location_and_feed_without_mixing_them(self) -> None:
        inputs = briefing_inputs_from_context(
            "User profile: Location: Stockholm. RSS feed: https://example.com/feed.xml"
        )

        self.assertEqual(inputs.location, "Stockholm")
        self.assertEqual(inputs.feed_urls, ("https://example.com/feed.xml",))

    def test_terminal_session_briefing_reads_weather_and_calendar_into_blocks(self) -> None:
        weather = RecordingConnector(
            "weather",
            "current",
            ServiceResult(
                summary="Stockholm: clear sky, 18°C",
                data={
                    "location": "Stockholm, Sweden",
                    "description": "clear sky",
                    "temperature_c": 18,
                    "wind_speed": 7,
                    "humidity": 55,
                },
            ),
        )
        calendar = RecordingConnector(
            "calendar",
            "list_events",
            ServiceResult(
                summary="calendar returned 1 event.",
                data={
                    "events": [
                        {
                            "id": "event-1",
                            "summary": "Design review",
                            "start": "2026-07-14T09:00:00+02:00",
                        }
                    ]
                },
            ),
        )
        provider = FixedCurationProvider(
            {
                "source_order": ["calendar", "weather"],
                "calendar_indices": [0],
                "news": [],
            }
        )
        runtime = AssistantRuntime(
            reasoning_provider=provider,
            service_registry=ServiceRegistry(
                connectors={"weather": weather, "calendar": calendar}
            ),
            connected_services={"calendar"},
        )
        runtime.update_user_profile_memory("Location: Stockholm", source="test")

        response = AssistantSession(awake=True, runtime=runtime).respond(
            TerminalMessage(text="give me my briefing")
        )

        self.assertEqual(response.response_source, "server-briefing")
        self.assertEqual(weather.requests[0].parameters["location"], "Stockholm")
        self.assertEqual(calendar.requests[0].action_name, "list_events")
        self.assertEqual(len(provider.requests), 1)
        self.assertEqual(response.blocks[0]["type"], "feed")
        children = response.blocks[0]["children"]
        self.assertEqual([child["type"] for child in children], ["stat", "stat", "meter"])
        self.assertEqual(children[0]["value"], "Design review")
        self.assertNotIn("Design review", response.speech)
        self.assertNotIn("18", response.speech)

    def test_project_briefing_uses_project_services_and_overview(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)
        users = UserRepository(connection)
        users.upsert(UserRecord(id="user-1", display_name="O"))
        projects = ProjectRepository(connection)
        notes = ProjectNoteRepository(connection)
        ConnectorRepository(connection).seed_from_registry(
            ServiceRegistry(
                connectors={
                    "weather": RecordingConnector(
                        "weather", "current", ServiceResult(summary="unused")
                    ),
                    "calendar": RecordingConnector(
                        "calendar", "list_events", ServiceResult(summary="unused")
                    ),
                }
            )
        )
        project = projects.create(user_id="user-1", name="Launch")
        projects.add_connector(project.id, "weather")
        notes.create(
            project_id=project.id,
            user_id="user-1",
            title="Overview",
            body="Location: Gothenburg",
        )
        weather = RecordingConnector(
            "weather",
            "current",
            ServiceResult(
                summary="Gothenburg weather",
                data={"location": "Gothenburg", "temperature_c": 12},
            ),
        )
        calendar = RecordingConnector(
            "calendar",
            "list_events",
            ServiceResult(summary="calendar", data={"events": []}),
        )
        runtime = AssistantRuntime(
            reasoning_provider=FixedCurationProvider(
                {"source_order": ["weather"], "calendar_indices": [], "news": []}
            ),
            service_registry=ServiceRegistry(
                connectors={"weather": weather, "calendar": calendar}
            ),
            connected_services={"calendar"},
            user_repository=users,
            project_repository=projects,
            project_note_repository=notes,
            project_user_id="user-1",
        )
        runtime.enter_project(project)

        response = runtime.respond(TerminalMessage(text="my briefing"))

        self.assertEqual(response.caption, "Launch briefing")
        self.assertEqual(response.current_project, "Launch")
        self.assertEqual(weather.requests[0].parameters["location"], "Gothenburg")
        self.assertEqual(calendar.requests, [])

    def test_project_connector_label_alone_never_grants_execution(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)
        users = UserRepository(connection)
        users.upsert(UserRecord(id="user-1", display_name="O"))
        projects = ProjectRepository(connection)
        notes = ProjectNoteRepository(connection)
        calendar = RecordingConnector(
            "calendar",
            "list_events",
            ServiceResult(summary="calendar", data={"events": []}),
        )
        registry = ServiceRegistry(connectors={"calendar": calendar})
        connectors = ConnectorRepository(connection)
        connectors.seed_from_registry(registry)
        project = projects.create(user_id="user-1", name="Launch")
        projects.add_connector(project.id, "calendar")
        runtime = AssistantRuntime(
            service_registry=registry,
            connector_repository=connectors,
            connector_user_id="user-1",
            user_repository=users,
            project_repository=projects,
            project_note_repository=notes,
            project_user_id="user-1",
        )
        runtime.enter_project(project)

        response = runtime.respond(TerminalMessage(text="my briefing"))

        self.assertEqual(calendar.requests, [])
        self.assertIn("Nothing is wired", response.speech)

    def test_connected_rss_is_brain_curated_into_news_card(self) -> None:
        rss = RecordingConnector(
            "rss",
            "read_feed",
            ServiceResult(
                summary="RSS returned 2 items.",
                data={
                    "items": [
                        {
                            "title": "Older",
                            "url": "https://example.com/older",
                            "summary": "Old details.",
                            "source": "Example Wire",
                        },
                        {
                            "title": "Useful",
                            "url": "https://example.com/useful",
                            "summary": "Long source details.",
                            "source": "Example Wire",
                            "published_at": "2026-07-13T09:00:00Z",
                        },
                    ]
                },
            ),
        )
        provider = FixedCurationProvider(
            {
                "source_order": ["rss"],
                "calendar_indices": [],
                "news": [
                    {
                        "index": 1,
                        "summary": "Curated useful detail.",
                        "expanded_body": "A slightly longer curated useful detail.",
                    }
                ],
            }
        )
        runtime = AssistantRuntime(
            reasoning_provider=provider,
            service_registry=ServiceRegistry(connectors={"rss": rss}),
            connected_services={"rss"},
        )
        runtime.update_user_profile_memory(
            "RSS feed: https://example.com/feed.xml",
            source="test",
        )

        response = runtime.respond(TerminalMessage(text="give me the daily briefing"))

        self.assertEqual(rss.requests[0].parameters["url"], "https://example.com/feed.xml")
        card = response.blocks[0]["children"][0]
        self.assertEqual(card["type"], "news_card")
        self.assertEqual(card["title"], "Useful")
        self.assertEqual(card["summary"], "Curated useful detail.")
        self.assertNotIn("Useful", response.speech)

    def test_empty_briefing_truthfully_offers_source_without_calling_brain(self) -> None:
        provider = FixedCurationProvider({})
        runtime = AssistantRuntime(
            reasoning_provider=provider,
            service_registry=ServiceRegistry(),
        )

        response = runtime.respond(TerminalMessage(text="briefing please"))

        self.assertIsNone(response.blocks)
        self.assertIn("connect a source", response.speech)
        self.assertEqual(provider.requests, [])

    def test_connected_rss_without_feed_asks_for_missing_source_detail(self) -> None:
        rss = RecordingConnector(
            "rss",
            "read_feed",
            ServiceResult(summary="unused"),
        )
        provider = FixedCurationProvider({})
        runtime = AssistantRuntime(
            reasoning_provider=provider,
            service_registry=ServiceRegistry(connectors={"rss": rss}),
            connected_services={"rss"},
        )

        response = runtime.respond(TerminalMessage(text="give me my briefing"))

        self.assertIn("still needs its location or feed", response.speech)
        self.assertEqual(rss.requests, [])
        self.assertEqual(provider.requests, [])


if __name__ == "__main__":
    unittest.main()
