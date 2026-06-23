import sqlite3
import unittest

from server.connectors.builtin import default_connectors
from server.connectors.services import ServiceRegistry
from server.storage import (
    AssistantSessionRepository,
    ConnectorConnectionRecord,
    ConnectorRepository,
    MemoryRepository,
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
            ["calendar", "files", "github", "notes", "web_search"],
        )
        self.assertEqual(definitions[-1].auth_type, "api_key")
        self.assertEqual(
            [action.name for action in repository.actions_for("github")],
            ["create_issue", "list_issues"],
        )
        self.assertEqual(
            [action.name for action in repository.actions_for("notes")],
            ["append", "create", "list", "search", "update"],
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
        self.assertEqual(
            repository.get_connection("user-1", "github"),
            ConnectorConnectionRecord(
                id=connection_id,
                user_id="user-1",
                connector_name="github",
                status="connected",
                external_account_label="octo",
            ),
        )
        self.assertEqual(repository.connected_service_names("user-1"), {"github"})

        repository.create_connection(
            user_id="user-1",
            connector_name="calendar",
            status="not_connected",
        )

        self.assertEqual(repository.connected_service_names("user-1"), {"github"})

        updated_connection_id = repository.create_connection(
            user_id="user-1",
            connector_name="github",
            status="not_connected",
        )

        self.assertEqual(updated_connection_id, connection_id)
        self.assertEqual(repository.connected_service_names("user-1"), set())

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

    def test_memory_repository_upserts_and_lists_memory(self) -> None:
        UserRepository(self.connection).upsert(
            UserRecord(id="user-1", display_name="O", email="o@example.com")
        )
        repository = MemoryRepository(self.connection)

        first = repository.upsert(
            user_id="user-1",
            kind="preference",
            content="User dislikes repeated wording.",
            confidence=0.8,
            source="server",
        )
        second = repository.upsert(
            user_id="user-1",
            kind="preference",
            content="User dislikes repeated wording.",
            confidence=1.0,
            source="user",
        )

        memories = repository.list_for_user("user-1")
        self.assertEqual(len(memories), 1)
        self.assertEqual(first.id, second.id)
        self.assertEqual(memories[0].confidence, 1.0)
        self.assertEqual(memories[0].source, "user")

    def test_memory_repository_searches_memory(self) -> None:
        UserRepository(self.connection).upsert(UserRecord(id="user-1", display_name="O"))
        repository = MemoryRepository(self.connection)
        repository.upsert(
            user_id="user-1",
            kind="routine",
            content="User wants live news alerts throughout the day.",
        )

        results = repository.search_for_user("user-1", "news")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].kind, "routine")

    def test_memory_repository_forgets_memory(self) -> None:
        UserRepository(self.connection).upsert(UserRecord(id="user-1", display_name="O"))
        repository = MemoryRepository(self.connection)
        repository.upsert(
            user_id="user-1",
            kind="preference",
            content="User wants fresh wording.",
        )

        forgotten = repository.forget_for_user("user-1", "fresh wording")

        self.assertEqual(len(forgotten), 1)
        self.assertEqual(repository.list_for_user("user-1"), [])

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
