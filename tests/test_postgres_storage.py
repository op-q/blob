import unittest

from server.storage.postgres import PostgresAssistantRepository
from server.storage.repositories import AssistantSessionRecord, UserRecord


class PostgresAssistantRepositoryTests(unittest.TestCase):
    def test_upsert_profile_commits_profile_write(self) -> None:
        connection = FakePostgresConnection()
        repository = PostgresAssistantRepository(connection)

        repository.upsert_profile(
            UserRecord(id="user-1", display_name="O", email="o@example.com")
        )

        self.assertEqual(connection.commit_count, 1)
        self.assertEqual(connection.rollback_count, 0)
        self.assertEqual(
            connection.executions[0]["params"],
            ("user-1", "O", "o@example.com"),
        )
        self.assertIn("public.profiles", connection.executions[0]["query"])

    def test_create_assistant_session_returns_inserted_session(self) -> None:
        connection = FakePostgresConnection(
            row={
                "id": "session-1",
                "user_id": "user-1",
                "client_kind": "terminal",
                "status": "active",
            }
        )
        repository = PostgresAssistantRepository(connection)

        session = repository.create_assistant_session("user-1", "terminal")

        self.assertEqual(
            session,
            AssistantSessionRecord(
                id="session-1",
                user_id="user-1",
                client_kind="terminal",
                status="active",
            ),
        )
        self.assertEqual(connection.commit_count, 1)
        self.assertIn("public.assistant_sessions", connection.executions[0]["query"])


class FakePostgresConnection:
    def __init__(self, row: dict[str, str] | None = None) -> None:
        self.row = row or {}
        self.executions: list[dict[str, object]] = []
        self.commit_count = 0
        self.rollback_count = 0

    def execute(self, query: str, params: tuple[object, ...]):  # type: ignore[no-untyped-def]
        self.executions.append({"query": query, "params": params})
        return FakeCursor(self.row)

    def commit(self) -> None:
        self.commit_count += 1

    def rollback(self) -> None:
        self.rollback_count += 1


class FakeCursor:
    def __init__(self, row: dict[str, str]) -> None:
        self.row = row

    def fetchone(self) -> dict[str, str]:
        return self.row


if __name__ == "__main__":
    unittest.main()
