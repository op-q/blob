import unittest

from server.connectors.execution import (
    ConnectorExecutionStatus,
    ConnectorExecutor,
)
from server.connectors.policy import (
    ConnectorAdmissionRequest,
    ConnectorAdmissionStatus,
    evaluate_connector_candidate,
    parse_connector_candidate,
)
from server.connectors.services import (
    ServiceAction,
    ServiceRequest,
    ServiceResult,
    ServiceRegistry,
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


if __name__ == "__main__":
    unittest.main()
