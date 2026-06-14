import sqlite3
import unittest

from server.connectors.builtin import default_connectors
from server.connectors.services import ServiceRegistry
from server.storage import (
    AssistantSessionRepository,
    ConnectorRepository,
    UserRecord,
    UserRepository,
    WorkerDefinitionRecord,
    WorkerRepository,
    initialize_database,
)


class StorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(self.connection)

    def tearDown(self) -> None:
        self.connection.close()

    def test_user_repository_upserts_user(self) -> None:
        repository = UserRepository(self.connection)

        repository.upsert(UserRecord(id="user-1", display_name="O", email="o@example.com"))

        user = repository.get("user-1")
        self.assertEqual(user, UserRecord(id="user-1", display_name="O", email="o@example.com"))

    def test_connector_repository_seeds_default_connectors(self) -> None:
        registry = ServiceRegistry()
        for connector in default_connectors():
            registry.register(connector)

        repository = ConnectorRepository(self.connection)
        repository.seed_from_registry(registry)

        definitions = repository.list_definitions()
        self.assertEqual(
            [definition.name for definition in definitions],
            ["calendar", "files", "github", "web_search"],
        )
        self.assertEqual(definitions[-1].auth_type, "api_key")
        self.assertEqual(
            [action.name for action in repository.actions_for("github")],
            ["create_issue", "list_issues"],
        )
        self.assertEqual(
            [action.name for action in repository.actions_for("web_search")],
            ["search_pages"],
        )

    def test_connector_connection_is_per_user(self) -> None:
        UserRepository(self.connection).upsert(UserRecord(id="user-1", display_name="O"))
        registry = ServiceRegistry()
        for connector in default_connectors():
            registry.register(connector)

        repository = ConnectorRepository(self.connection)
        repository.seed_from_registry(registry)

        connection_id = repository.create_connection(
            user_id="user-1",
            connector_name="github",
            status="connected",
            external_account_label="octo",
        )

        self.assertTrue(connection_id)

    def test_assistant_session_repository_creates_session_for_user(self) -> None:
        UserRepository(self.connection).upsert(
            UserRecord(id="user-1", display_name="O", email="o@example.com")
        )
        repository = AssistantSessionRepository(self.connection)

        session = repository.create(user_id="user-1", client_kind="terminal")

        stored_session = repository.get(session.id)
        self.assertEqual(stored_session, session)
        self.assertEqual(session.user_id, "user-1")
        self.assertEqual(session.client_kind, "terminal")
        self.assertEqual(session.status, "active")

    def test_worker_repository_upserts_worker_definition(self) -> None:
        repository = WorkerRepository(self.connection)

        repository.upsert_definition(
            WorkerDefinitionRecord(
                name="github.issue_sync",
                connector_name=None,
                description="Sync GitHub issues.",
            )
        )

        workers = repository.list_definitions()
        self.assertEqual(workers[0].name, "github.issue_sync")


if __name__ == "__main__":
    unittest.main()
