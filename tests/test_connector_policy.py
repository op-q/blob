import unittest

from server.connectors.policy import (
    ConnectorAdmissionRequest,
    ConnectorAdmissionStatus,
    evaluate_connector_candidate,
    parse_connector_candidate,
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


if __name__ == "__main__":
    unittest.main()
