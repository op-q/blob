import unittest

from server.connectors.notes import NotesConnector
from server.connectors.services import ServiceRequest


class NotesConnectorTests(unittest.TestCase):
    def test_notes_connector_creates_searches_lists_and_appends_notes(self) -> None:
        connector = NotesConnector()

        created = connector.run(
            ServiceRequest(
                service_name="notes",
                action_name="create",
                parameters={"title": "roadmap", "body": "memory first"},
            )
        )
        searched = connector.run(
            ServiceRequest(
                service_name="notes",
                action_name="search",
                parameters={"query": "roadmap"},
            )
        )
        appended = connector.run(
            ServiceRequest(
                service_name="notes",
                action_name="append",
                parameters={"note_id": "roadmap", "text": "mobile second"},
            )
        )
        listed = connector.run(
            ServiceRequest(service_name="notes", action_name="list")
        )

        self.assertIn("Created note", created.summary)
        self.assertEqual(len(searched.data["notes"]), 1)
        self.assertIn("Appended", appended.summary)
        self.assertIn("mobile second", listed.data["notes"][0]["body"])

    def test_notes_connector_reports_missing_inputs(self) -> None:
        connector = NotesConnector()

        result = connector.run(
            ServiceRequest(service_name="notes", action_name="create")
        )

        self.assertEqual(result.data["error"], "missing_input")
        self.assertIn("needs", result.summary)


if __name__ == "__main__":
    unittest.main()
