from __future__ import annotations

import json
import unittest

from server.assistant_api.runtime import AssistantRuntime
from server.connectors.builtin import StaticConnector, default_connectors
from server.connectors.services import (
    ActionParameter,
    ServiceAction,
    ServiceRegistry,
)


class ConnectorActionSchemaTests(unittest.TestCase):
    def test_action_parameters_round_trip_through_json_schema(self) -> None:
        action = ServiceAction(
            name="lookup",
            description="Look up one record.",
            parameters=(
                ActionParameter("query", "string", True, "Words to find."),
                ActionParameter("limit", "integer", False, "Maximum rows."),
            ),
        )

        schema = json.loads(action.input_schema_json)
        self.assertEqual(schema["required"], ["query"])
        self.assertEqual(schema["properties"]["limit"]["type"], "integer")

        restored = ServiceAction(
            name="lookup",
            description="Look up one record.",
            input_schema_json=action.input_schema_json,
        )
        self.assertEqual(restored.parameters, action.parameters)

    def test_executable_builtin_actions_describe_real_parameters(self) -> None:
        connectors = {connector.name: connector for connector in default_connectors()}
        expected = {
            "calendar": {
                "list_events": ("calendar_id", "max_results"),
                "create_event": (
                    "summary",
                    "start",
                    "end",
                    "calendar_id",
                    "location",
                    "description",
                    "time_zone",
                ),
                "update_event": (
                    "event_id",
                    "calendar_id",
                    "summary",
                    "start",
                    "end",
                    "location",
                    "description",
                    "time_zone",
                ),
                "delete_event": ("event_id", "calendar_id"),
            },
            "codex_cloud": {
                "ask_code": ("prompt", "model"),
                "submit_task": ("task", "context", "model"),
                "check_key": (),
            },
            "elevenlabs": {"synthesize_speech": ("text",)},
            "github": {
                "read_repo": ("repo",),
                "open_pr": ("repo", "title", "files", "body", "base", "branch"),
            },
            "local_tts": {"synthesize_speech": ("text",)},
            "notes": {
                "create": ("title", "body"),
                "search": ("query", "limit"),
                "list": ("limit",),
                "append": ("note_id", "text"),
                "update": ("note_id", "title", "body"),
            },
            "rss": {"read_feed": ("url", "limit")},
            "weather": {"current": ("location",)},
            "web_search": {"search_pages": ("query", "count", "freshness")},
        }

        for connector_name, action_parameters in expected.items():
            connector = connectors[connector_name]
            actual = {
                action.name: tuple(parameter.name for parameter in action.parameters)
                for action in connector.actions
            }
            self.assertEqual(actual, action_parameters, connector_name)

    def test_callable_grounding_lists_two_connected_and_hides_unconnected(self) -> None:
        alpha = StaticConnector(
            name="alpha",
            actions=(
                ServiceAction(
                    name="read",
                    description="Read alpha.",
                    parameters=(
                        ActionParameter("query", "string", True, "Words to find."),
                    ),
                ),
            ),
        )
        beta = StaticConnector(
            name="beta",
            actions=(
                ServiceAction(
                    name="write",
                    description="Write beta.",
                    requires_approval=True,
                    parameters=(
                        ActionParameter("text", "string", True, "Text to write."),
                    ),
                ),
                ServiceAction(
                    name="blocked",
                    description="Blocked beta action.",
                    policy_status="blocked",
                ),
            ),
        )
        gamma = StaticConnector(
            name="gamma",
            actions=(ServiceAction(name="read", description="Read gamma."),),
        )
        runtime = AssistantRuntime(
            service_registry=ServiceRegistry(
                connectors={connector.name: connector for connector in (alpha, beta, gamma)}
            ),
            connected_services={"alpha", "beta"},
        )

        status_grounding = "\n".join(runtime.connector_grounding_lines())
        callable_grounding = "\n".join(runtime.callable_tool_grounding_lines())

        self.assertIn("- gamma: not_connected", status_grounding)
        self.assertIn("alpha.read(query:string required)", callable_grounding)
        self.assertIn("beta.write(text:string required)", callable_grounding)
        self.assertIn("approval=per_call", callable_grounding)
        self.assertNotIn("beta.blocked", callable_grounding)
        self.assertNotIn("gamma.read", callable_grounding)


if __name__ == "__main__":
    unittest.main()
