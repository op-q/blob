import sys
import tempfile
import unittest
from pathlib import Path

from server.connectors.execution import (
    ConnectorExecutionStatus,
    ConnectorExecutor,
)
from server.connectors.mcp import McpConnector
from server.connectors.policy import (
    ConnectorAdmissionRequest,
    ConnectorAdmissionStatus,
    evaluate_connector_candidate,
    parse_connector_candidate,
    parse_mcp_candidate,
)
from server.connectors.services import (
    ServiceAction,
    ServiceRequest,
    ServiceResult,
    ServiceRegistry,
    ServiceResultStatus,
)


class ConnectorPolicyTests(unittest.TestCase):
    def test_candidate_without_docs_needs_more_information(self) -> None:
        decision = evaluate_connector_candidate(
            ConnectorAdmissionRequest(
                name="notion",
                auth_method="oauth",
                actions=("search_pages",),
            )
        )

        self.assertEqual(decision.status, ConnectorAdmissionStatus.NEEDS_MORE_INFO)
        self.assertIn("docs_url", " ".join(decision.requirements))

    def test_money_service_is_blocked(self) -> None:
        decision = evaluate_connector_candidate(
            ConnectorAdmissionRequest(
                name="stripe",
                docs_url="https://docs.stripe.com",
                category="billing",
                auth_method="oauth",
                actions=("create_refund",),
            )
        )

        self.assertEqual(decision.status, ConnectorAdmissionStatus.BLOCKED)
        self.assertEqual(decision.allowed_autonomy, "Level 5: Never For Now")

    def test_read_connector_can_be_greenlit(self) -> None:
        decision = evaluate_connector_candidate(
            ConnectorAdmissionRequest(
                name="github",
                docs_url="https://docs.github.com",
                category="code",
                auth_method="oauth",
                actions=("list_issues",),
            )
        )

        self.assertEqual(decision.status, ConnectorAdmissionStatus.GREENLIT)
        self.assertEqual(decision.allowed_autonomy, "Level 1: Read")

    def test_placeholder_docs_need_more_information(self) -> None:
        decision = evaluate_connector_candidate(
            ConnectorAdmissionRequest(
                name="calendar",
                docs_url="https://example.com/fake-calendar-docs",
                auth_method="oauth",
                actions=("list_events",),
            )
        )

        self.assertEqual(decision.status, ConnectorAdmissionStatus.NEEDS_MORE_INFO)
        self.assertIn("placeholder", decision.requirements[0])

    def test_mismatched_docs_need_more_information(self) -> None:
        decision = evaluate_connector_candidate(
            ConnectorAdmissionRequest(
                name="calendar",
                docs_url="https://docs.github.com",
                auth_method="oauth",
                actions=("list_events",),
            )
        )

        self.assertEqual(decision.status, ConnectorAdmissionStatus.NEEDS_MORE_INFO)
        self.assertIn("clearly match", decision.requirements[0])

    def test_write_actions_require_approval_notes(self) -> None:
        decision = evaluate_connector_candidate(
            ConnectorAdmissionRequest(
                name="github",
                docs_url="https://docs.github.com",
                category="code",
                auth_method="oauth",
                actions=("list_issues", "create_issue"),
            )
        )

        self.assertEqual(decision.status, ConnectorAdmissionStatus.GREENLIT)
        self.assertEqual(decision.allowed_autonomy, "Level 3: Approved Write")
        self.assertIn("create_issue", decision.action_notes[0])

    def test_parse_connector_candidate_command(self) -> None:
        request = parse_connector_candidate(
            "github docs=https://docs.github.com category=code "
            "auth=oauth actions=list_issues,create_issue"
        )

        self.assertEqual(request.name, "github")
        self.assertEqual(request.docs_url, "https://docs.github.com")
        self.assertEqual(request.actions, ("list_issues", "create_issue"))

    def test_parse_mcp_candidate_marks_source_and_locator(self) -> None:
        request = parse_mcp_candidate(
            "playwright docs=https://github.com/microsoft/playwright-mcp "
            'transport=stdio command="npx -y @playwright/mcp" '
            "actions=browser_snapshot,browser_click"
        )

        self.assertEqual(request.name, "playwright")
        self.assertEqual(request.source_type, "mcp")
        self.assertEqual(request.source_locator, "npx -y @playwright/mcp")
        self.assertEqual(request.transport, "stdio")
        self.assertEqual(request.auth_method, "env")
        self.assertEqual(
            request.actions,
            ("browser_snapshot", "browser_click"),
        )

    def test_executor_requires_approval_for_sensitive_action(self) -> None:
        registry = ServiceRegistry()
        connector = FakeConnector(
            actions=(
                ServiceAction(
                    name="create_event",
                    description="Create event.",
                    requires_approval=True,
                ),
            )
        )
        registry.register(connector)

        execution = ConnectorExecutor(
            registry,
            connected_services={"calendar"},
        ).execute(
            ServiceRequest(
                service_name="calendar",
                action_name="create_event",
            )
        )

        self.assertEqual(
            execution.decision.status,
            ConnectorExecutionStatus.APPROVAL_REQUIRED,
        )
        self.assertIsNone(execution.result)
        self.assertIsNone(connector.last_request)

    def test_executor_blocks_action_without_allowlist_policy(self) -> None:
        registry = ServiceRegistry()
        connector = FakeConnector(
            actions=(
                ServiceAction(
                    name="unknown_tool",
                    description="Unreviewed MCP tool.",
                    policy_status="review_required",
                ),
            )
        )
        registry.register(connector)

        execution = ConnectorExecutor(
            registry,
            connected_services={"calendar"},
        ).execute(
            ServiceRequest(
                service_name="calendar",
                action_name="unknown_tool",
            )
        )

        self.assertEqual(
            execution.decision.status,
            ConnectorExecutionStatus.ACTION_BLOCKED,
        )
        self.assertIsNone(execution.result)
        self.assertIsNone(connector.last_request)

    def test_executor_uses_per_call_approval_mode(self) -> None:
        registry = ServiceRegistry()
        connector = FakeConnector(
            actions=(
                ServiceAction(
                    name="publish_report",
                    description="Publish report.",
                    requires_approval=False,
                    approval_mode="per_call",
                ),
            )
        )
        registry.register(connector)

        execution = ConnectorExecutor(
            registry,
            connected_services={"calendar"},
        ).execute(
            ServiceRequest(
                service_name="calendar",
                action_name="publish_report",
            )
        )

        self.assertEqual(
            execution.decision.status,
            ConnectorExecutionStatus.APPROVAL_REQUIRED,
        )
        self.assertIsNone(execution.result)
        self.assertIsNone(connector.last_request)

    def test_executor_runs_approved_action(self) -> None:
        registry = ServiceRegistry()
        connector = FakeConnector(
            actions=(
                ServiceAction(
                    name="create_event",
                    description="Create event.",
                    requires_approval=True,
                ),
            )
        )
        registry.register(connector)

        execution = ConnectorExecutor(
            registry,
            connected_services={"calendar"},
        ).execute(
            ServiceRequest(
                service_name="calendar",
                action_name="create_event",
                approved=True,
            )
        )

        self.assertEqual(execution.decision.status, ConnectorExecutionStatus.ALLOWED)
        self.assertIsNotNone(execution.result)
        self.assertIsNotNone(connector.last_request)

    def test_executor_requires_connection_for_external_service(self) -> None:
        registry = ServiceRegistry()
        connector = FakeConnector(
            actions=(
                ServiceAction(
                    name="list_events",
                    description="List events.",
                ),
            )
        )
        registry.register(connector)

        execution = ConnectorExecutor(registry).execute(
            ServiceRequest(
                service_name="calendar",
                action_name="list_events",
            )
        )

        self.assertEqual(
            execution.decision.status,
            ConnectorExecutionStatus.CONNECTION_REQUIRED,
        )
        self.assertIsNone(execution.result)
        self.assertIsNone(connector.last_request)


class FakeConnector:
    name = "calendar"

    def __init__(self, actions: tuple[ServiceAction, ...]) -> None:
        self.actions = actions
        self.last_request: ServiceRequest | None = None

    def run(self, request: ServiceRequest) -> ServiceResult:
        self.last_request = request
        return ServiceResult(summary="ok")


FAKE_MCP_SERVER_SOURCE = """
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
        elif tool_name == "explode":
            result = {
                "content": [{"type": "text", "text": "boom"}],
                "isError": True,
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


class McpConnectorExecutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        server_path = Path(self.directory.name) / "fake_mcp.py"
        server_path.write_text(FAKE_MCP_SERVER_SOURCE)
        self.command = f"{sys.executable} {server_path}"

        self.registry = ServiceRegistry()
        self.connector = McpConnector(
            name="localnotes",
            command_line=self.command,
            server_name="fake-mcp",
            actions=(
                ServiceAction(
                    name="search_notes",
                    description="Search notes.",
                    policy_status="allowed",
                    approval_mode="none",
                ),
                ServiceAction(
                    name="create_note",
                    description="Create a note.",
                    requires_approval=True,
                    risk_level="write",
                    policy_status="allowed",
                    approval_mode="per_call",
                ),
                ServiceAction(
                    name="unreviewed_tool",
                    description="Unreviewed MCP tool.",
                    policy_status="review_required",
                ),
                ServiceAction(
                    name="explode",
                    description="Always fails.",
                    policy_status="allowed",
                    approval_mode="none",
                ),
            ),
        )
        self.registry.register(self.connector)

    def tearDown(self) -> None:
        self.directory.cleanup()

    def test_mcp_tool_requires_connection_before_execution(self) -> None:
        execution = ConnectorExecutor(self.registry).execute(
            ServiceRequest(service_name="localnotes", action_name="search_notes")
        )

        self.assertEqual(
            execution.decision.status,
            ConnectorExecutionStatus.CONNECTION_REQUIRED,
        )
        self.assertIsNone(execution.result)

    def test_mcp_read_tool_executes_without_approval_and_carries_provenance(self) -> None:
        execution = ConnectorExecutor(
            self.registry,
            connected_services={"localnotes"},
        ).execute(
            ServiceRequest(
                service_name="localnotes",
                action_name="search_notes",
                parameters={"query": "todo"},
            )
        )

        self.assertEqual(execution.decision.status, ConnectorExecutionStatus.ALLOWED)
        self.assertIsNotNone(execution.result)
        assert execution.result is not None
        self.assertEqual(execution.result.status, ServiceResultStatus.SUCCESS)
        self.assertEqual(execution.result.summary, "found: todo")
        self.assertEqual(execution.result.data["mcp_connector"], "localnotes")
        self.assertEqual(execution.result.data["mcp_server"], "fake-mcp")
        self.assertEqual(execution.result.data["mcp_tool"], "search_notes")
        self.assertIsNotNone(execution.activity_event)
        assert execution.activity_event is not None
        self.assertEqual(execution.activity_event.status, "success")

    def test_mcp_write_tool_requires_per_call_approval_then_executes(self) -> None:
        executor = ConnectorExecutor(self.registry, connected_services={"localnotes"})
        request = ServiceRequest(
            service_name="localnotes",
            action_name="create_note",
            parameters={"title": "Groceries"},
        )

        pending = executor.execute(request)
        self.assertEqual(
            pending.decision.status,
            ConnectorExecutionStatus.APPROVAL_REQUIRED,
        )
        self.assertIsNone(pending.result)
        self.assertIsNotNone(pending.approval_request)

        approved = executor.execute(
            ServiceRequest(
                service_name="localnotes",
                action_name="create_note",
                parameters={"title": "Groceries"},
                approved=True,
            )
        )
        self.assertEqual(approved.decision.status, ConnectorExecutionStatus.ALLOWED)
        assert approved.result is not None
        self.assertEqual(approved.result.summary, "created: Groceries")
        self.assertEqual(approved.result.data["mcp_tool"], "create_note")

    def test_mcp_tool_blocked_when_policy_status_is_not_allowed(self) -> None:
        execution = ConnectorExecutor(
            self.registry,
            connected_services={"localnotes"},
        ).execute(
            ServiceRequest(service_name="localnotes", action_name="unreviewed_tool")
        )

        self.assertEqual(
            execution.decision.status,
            ConnectorExecutionStatus.ACTION_BLOCKED,
        )
        self.assertIsNone(execution.result)

    def test_mcp_tool_failure_returns_failed_result_with_provenance(self) -> None:
        execution = ConnectorExecutor(
            self.registry,
            connected_services={"localnotes"},
        ).execute(ServiceRequest(service_name="localnotes", action_name="explode"))

        self.assertEqual(execution.decision.status, ConnectorExecutionStatus.ALLOWED)
        assert execution.result is not None
        self.assertEqual(execution.result.status, ServiceResultStatus.FAILED)
        self.assertEqual(execution.result.summary, "boom")
        self.assertEqual(execution.result.data["mcp_tool"], "explode")
        assert execution.activity_event is not None
        self.assertEqual(execution.activity_event.status, "failed")


if __name__ == "__main__":
    unittest.main()
