import sqlite3
import tempfile
import threading
import unittest
from datetime import UTC, datetime
from pathlib import Path

from server.connectors.builtin import default_connectors
from server.connectors.services import ServiceAction, ServiceRegistry
from server.storage import (
    AssistantSessionRepository,
    AutopilotActivityRecord,
    AutopilotActivityRepository,
    AutopilotPermissionRepository,
    ConnectorConnectionRecord,
    ConnectorDefinitionRecord,
    ConnectorRepository,
    MemoryRepository,
    ProjectRepository,
    QueuedTaskRecord,
    QueuedTaskRepository,
    ScheduledItemRepository,
    TaskCapsuleRecord,
    TaskRepository,
    UserRecord,
    UserRepository,
    WorkerDefinitionRecord,
    WorkerRepository,
    connect,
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

    def test_account_access_schema_tracks_verified_trial_start(self) -> None:
        columns = {
            row["name"]
            for row in self.connection.execute("PRAGMA table_info(account_access)")
        }

        self.assertIn("trial_started_at", columns)
        self.assertIn("trial_ends_at", columns)
        self.assertIn("dormancy_warned_at", columns)

    def test_existing_account_access_table_gets_trial_start_column(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute(
            """
            CREATE TABLE account_access (
                user_id TEXT PRIMARY KEY,
                role TEXT NOT NULL DEFAULT 'user',
                trial_ends_at TEXT
            )
            """
        )
        self.addCleanup(connection.close)

        initialize_database(connection)

        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(account_access)")
        }
        self.assertIn("trial_started_at", columns)
        self.assertIn("dormancy_warned_at", columns)

    def test_connector_repository_seeds_default_connectors(self) -> None:
        registry = ServiceRegistry()
        for connector in default_connectors():
            registry.register(connector)

        repository = ConnectorRepository(self.connection)
        repository.seed_from_registry(registry)

        definitions = repository.list_definitions()
        self.assertEqual(
            [definition.name for definition in definitions],
            [
                "calendar",
                "codex_cloud",
                "elevenlabs",
                "files",
                "github",
                "local_tts",
                "notes",
                "rss",
                "weather",
                "web_search",
            ],
        )
        self.assertEqual(definitions[-1].auth_type, "api_key")
        self.assertEqual(
            [action.name for action in repository.actions_for("elevenlabs")],
            ["synthesize_speech"],
        )
        self.assertEqual(
            [action.name for action in repository.actions_for("github")],
            ["open_pr", "read_repo"],
        )
        self.assertEqual(
            [action.name for action in repository.actions_for("notes")],
            ["append", "create", "list", "search", "update"],
        )
        self.assertEqual(
            [action.name for action in repository.actions_for("rss")],
            ["read_feed"],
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

    def test_connector_connections_support_global_and_project_scopes(self) -> None:
        UserRepository(self.connection).upsert(
            UserRecord(id="user-1", display_name="O")
        )
        registry = ServiceRegistry()
        for connector in default_connectors():
            registry.register(connector)
        repository = ConnectorRepository(self.connection)
        repository.seed_from_registry(registry)
        projects = ProjectRepository(self.connection)
        alpha = projects.create(user_id="user-1", name="alpha")
        beta = projects.create(user_id="user-1", name="beta")

        global_id = repository.create_connection(
            user_id="user-1",
            connector_name="github",
            status="connected",
            external_account_label="global",
        )
        alpha_id = repository.create_connection(
            user_id="user-1",
            connector_name="github",
            project_id=alpha.id,
            status="connected",
            external_account_label="alpha",
        )
        repository.create_connection(
            user_id="user-1",
            connector_name="calendar",
            project_id=alpha.id,
            status="connected",
        )
        updated_alpha_id = repository.create_connection(
            user_id="user-1",
            connector_name="github",
            project_id=alpha.id,
            status="connected",
            external_account_label="alpha-updated",
        )

        self.assertNotEqual(global_id, alpha_id)
        self.assertEqual(updated_alpha_id, alpha_id)
        self.assertEqual(
            repository.get_connection("user-1", "github").external_account_label,
            "global",
        )
        self.assertEqual(
            repository.get_connection(
                "user-1",
                "github",
                project_id=alpha.id,
            ).external_account_label,
            "alpha-updated",
        )
        self.assertEqual(
            repository.global_connected_service_names("user-1"),
            {"github"},
        )
        self.assertEqual(
            repository.project_connected_service_names("user-1", alpha.id),
            {"calendar", "github"},
        )
        self.assertEqual(
            repository.effective_connected_service_names("user-1", alpha.id),
            {"calendar", "github"},
        )
        self.assertEqual(
            repository.effective_connected_service_names("user-1", beta.id),
            {"github"},
        )
        self.assertEqual(
            [row.project_id for row in repository.list_connections_for_user("user-1")],
            [None],
        )

    def test_project_scoped_connection_cascades_without_touching_global(self) -> None:
        UserRepository(self.connection).upsert(
            UserRecord(id="user-1", display_name="O")
        )
        registry = ServiceRegistry()
        for connector in default_connectors():
            registry.register(connector)
        repository = ConnectorRepository(self.connection)
        repository.seed_from_registry(registry)
        project = ProjectRepository(self.connection).create(
            user_id="user-1",
            name="alpha",
        )
        repository.create_connection(
            user_id="user-1",
            connector_name="github",
            status="connected",
        )
        repository.create_connection(
            user_id="user-1",
            connector_name="github",
            project_id=project.id,
            status="connected",
        )

        with self.connection:
            self.connection.execute("DELETE FROM projects WHERE id = ?", (project.id,))

        self.assertIsNotNone(repository.get_connection("user-1", "github"))
        self.assertIsNone(
            repository.get_connection(
                "user-1",
                "github",
                project_id=project.id,
            )
        )

    def test_existing_global_connector_rows_upgrade_without_behavior_change(self) -> None:
        UserRepository(self.connection).upsert(
            UserRecord(id="user-1", display_name="O")
        )
        registry = ServiceRegistry()
        for connector in default_connectors():
            registry.register(connector)
        repository = ConnectorRepository(self.connection)
        repository.seed_from_registry(registry)
        original_id = repository.create_connection(
            user_id="user-1",
            connector_name="github",
            status="connected",
            external_account_label="legacy-global",
        )

        with self.connection:
            self.connection.execute(
                "ALTER TABLE user_connector_connections RENAME TO scoped_source"
            )
            self.connection.execute(
                """
                CREATE TABLE user_connector_connections (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    connector_name TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'not_connected',
                    external_account_label TEXT,
                    credentials_encrypted TEXT,
                    credential_salt TEXT,
                    connect_url TEXT,
                    connected_account_label TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE (user_id, connector_name),
                    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
                    FOREIGN KEY (connector_name)
                        REFERENCES connector_definitions (name) ON DELETE CASCADE
                )
                """
            )
            self.connection.execute(
                """
                INSERT INTO user_connector_connections
                    (
                        id, user_id, connector_name, status,
                        external_account_label, credentials_encrypted,
                        credential_salt, connect_url, connected_account_label,
                        created_at, updated_at
                    )
                SELECT
                    id, user_id, connector_name, status,
                    external_account_label, credentials_encrypted,
                    credential_salt, connect_url, connected_account_label,
                    created_at, updated_at
                FROM scoped_source
                """
            )
            self.connection.execute("DROP TABLE scoped_source")

        initialize_database(self.connection)
        upgraded = ConnectorRepository(self.connection)
        row = upgraded.get_connection("user-1", "github")
        project = ProjectRepository(self.connection).create(
            user_id="user-1",
            name="alpha",
        )
        project_id = upgraded.create_connection(
            user_id="user-1",
            connector_name="github",
            project_id=project.id,
            status="connected",
        )

        self.assertEqual(row.id, original_id)
        self.assertIsNone(row.project_id)
        self.assertEqual(row.external_account_label, "legacy-global")
        self.assertNotEqual(project_id, original_id)
        self.assertEqual(upgraded.connected_service_names("user-1"), {"github"})

    def test_connector_scope_schema_has_cascade_and_coalesce_uniqueness(self) -> None:
        columns = {
            row["name"]
            for row in self.connection.execute(
                "PRAGMA table_info(user_connector_connections)"
            )
        }
        foreign_keys = self.connection.execute(
            "PRAGMA foreign_key_list(user_connector_connections)"
        ).fetchall()
        index_sql = self.connection.execute(
            """
            SELECT sql FROM sqlite_master
            WHERE type = 'index' AND name = ?
            """,
            ("user_connector_connections_scope_idx",),
        ).fetchone()["sql"]

        self.assertIn("project_id", columns)
        self.assertTrue(
            any(
                row["from"] == "project_id"
                and row["table"] == "projects"
                and row["on_delete"] == "CASCADE"
                for row in foreign_keys
            )
        )
        self.assertIn("COALESCE(project_id, '')", index_sql)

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

    def test_task_repository_tracks_one_current_capsule_and_run_log(self) -> None:
        UserRepository(self.connection).upsert(UserRecord(id="user-1", display_name="O"))
        repository = TaskRepository(self.connection)

        first = repository.create_current(
            user_id="user-1",
            objective="Build the operator loop.",
            next_action="Add task commands.",
            budget="one hour",
        )
        repository.add_run_entry(task_id=first.id, summary="Created the first task.")
        updated = repository.update_current(
            user_id="user-1",
            status="blocked",
            blocker="Need a product decision.",
        )

        self.assertEqual(
            updated,
            TaskCapsuleRecord(
                id=first.id,
                user_id="user-1",
                objective="Build the operator loop.",
                status="blocked",
                next_action="Add task commands.",
                blocker="Need a product decision.",
                budget="one hour",
            ),
        )
        self.assertEqual(
            [entry.summary for entry in repository.list_run_entries(first.id)],
            ["Created the first task."],
        )

        second = repository.create_current(
            user_id="user-1",
            objective="Draft the worker packet.",
        )

        self.assertEqual(repository.get_current("user-1"), second)
        self.assertEqual(repository.get(first.id).status, "stopped")

    def test_task_repository_restores_stopped_capsule_as_only_current(self) -> None:
        UserRepository(self.connection).upsert(UserRecord(id="user-1", display_name="O"))
        repository = TaskRepository(self.connection)
        preserved = repository.create_current(
            user_id="user-1",
            objective="Keep the user's place.",
        )
        autopilot = repository.create_current(
            user_id="user-1",
            objective="Run autopilot.",
        )

        restored = repository.restore_status(
            task_id=preserved.id,
            status="paused",
        )

        self.assertEqual(restored.status, "paused")
        self.assertEqual(repository.get_current("user-1"), restored)
        self.assertEqual(repository.get(autopilot.id).status, "stopped")

    def test_scheduled_item_repository_round_trips_due_and_advance(self) -> None:
        UserRepository(self.connection).upsert(UserRecord(id="user-1", display_name="O"))
        repository = ScheduledItemRepository(self.connection)
        scheduled_for = datetime(2026, 7, 13, 16, 0, tzinfo=UTC)

        item = repository.create(
            user_id="user-1",
            kind="reminder",
            spec_text="Remind me to call mom at 6pm.",
            schedule={"kind": "at", "at": "2026-07-13T18:00:00+02:00"},
            timezone="Europe/Stockholm",
            next_fire_at=scheduled_for,
            action={"type": "speak", "text": "Call mom."},
        )

        self.assertEqual(repository.list_for_user("user-1"), [item])
        self.assertEqual(repository.due(datetime(2026, 7, 13, 15, 59, tzinfo=UTC)), [])
        self.assertEqual(repository.due(scheduled_for), [item])

        advanced = repository.mark_fired(
            item_id=item.id,
            fired_at=scheduled_for,
            next_fire_at=datetime(2026, 7, 14, 16, 0, tzinfo=UTC),
            last_result="Queued delivery.",
        )

        self.assertEqual(advanced.status, "active")
        self.assertEqual(advanced.last_result, "Queued delivery.")
        self.assertEqual(repository.due(scheduled_for), [])

    def test_queued_task_repository_round_trips_orders_and_updates_status(self) -> None:
        UserRepository(self.connection).upsert(UserRecord(id="user-1", display_name="O"))
        project = ProjectRepository(self.connection).create(
            user_id="user-1",
            name="Blob",
        )
        repository = QueuedTaskRepository(self.connection)

        first = repository.create(
            user_id="user-1",
            project_id=project.id,
            title="Fix the wake flow",
            detail="Keep the mic honest.",
        )
        second = repository.create(
            user_id="user-1",
            title="Write the release note",
        )

        self.assertEqual(repository.get(first.id), first)
        self.assertEqual(repository.list_for_user("user-1"), [first, second])
        self.assertEqual(
            repository.list_for_project(user_id="user-1", project_id=project.id),
            [first],
        )

        scheduled = repository.mark_scheduled(
            user_id="user-1",
            task_id=first.id,
            scheduled_item_id=ScheduledItemRepository(self.connection).create(
                user_id="user-1",
                project_id=project.id,
                kind="scheduled_task",
                spec_text="Schedule task 1 for tomorrow at 9am.",
                schedule={"kind": "at", "at": "2026-07-14T09:00:00+02:00"},
                timezone="Europe/Stockholm",
                next_fire_at=datetime(2026, 7, 14, 7, 0, tzinfo=UTC),
                action={"type": "task_due", "task_id": first.id},
            ).id,
        )
        released = repository.release_due_schedule(
            user_id="user-1",
            task_id=first.id,
            scheduled_item_id=scheduled.scheduled_item_id,
        )
        rescheduled = repository.mark_scheduled(
            user_id="user-1",
            task_id=first.id,
            scheduled_item_id=scheduled.scheduled_item_id,
        )
        completed = repository.complete(user_id="user-1", task_id=first.id)
        cancelled = repository.cancel(user_id="user-1", task_id=second.id)

        self.assertEqual(scheduled.status, "scheduled")
        self.assertEqual(released.status, "queued")
        self.assertIsNone(released.scheduled_item_id)
        self.assertEqual(rescheduled.status, "scheduled")
        self.assertEqual(completed.status, "done")
        self.assertEqual(cancelled.status, "cancelled")
        self.assertEqual(repository.list_for_user("user-1"), [])
        self.assertEqual(
            repository.list_for_user(
                "user-1",
                statuses=("queued", "scheduled", "done", "cancelled"),
            ),
            [completed, cancelled],
        )

    def test_queued_task_repository_is_user_scoped(self) -> None:
        users = UserRepository(self.connection)
        users.upsert(UserRecord(id="user-1", display_name="O"))
        users.upsert(UserRecord(id="user-2", display_name="P"))
        repository = QueuedTaskRepository(self.connection)
        task = repository.create(user_id="user-1", title="Private task")

        self.assertIsNone(repository.get_for_user("user-2", task.id))
        self.assertIsNone(repository.cancel(user_id="user-2", task_id=task.id))
        self.assertEqual(repository.get(task.id).status, "queued")

    def test_scheduled_item_repository_pause_cancel_and_one_shot_completion(self) -> None:
        UserRepository(self.connection).upsert(UserRecord(id="user-1", display_name="O"))
        repository = ScheduledItemRepository(self.connection)
        scheduled_for = datetime(2026, 7, 13, 16, 0, tzinfo=UTC)
        item = repository.create(
            user_id="user-1",
            kind="reminder",
            spec_text="Call mom.",
            schedule={"kind": "at", "at": "2026-07-13T18:00:00+02:00"},
            timezone="Europe/Stockholm",
            next_fire_at=scheduled_for,
            action={"type": "speak", "text": "Call mom."},
        )

        self.assertEqual(repository.pause(user_id="user-1", item_id=item.id).status, "paused")
        self.assertEqual(repository.cancel(user_id="user-1", item_id=item.id).status, "cancelled")

        second = repository.create(
            user_id="user-1",
            kind="reminder",
            spec_text="Stretch.",
            schedule={"kind": "at", "at": "2026-07-13T18:00:00+02:00"},
            timezone="Europe/Stockholm",
            next_fire_at=scheduled_for,
            action={"type": "speak", "text": "Stretch."},
        )
        completed = repository.mark_fired(
            item_id=second.id,
            fired_at=scheduled_for,
            next_fire_at=None,
            last_result="Queued delivery.",
        )
        self.assertEqual(completed.status, "done")

    def test_scheduled_item_survives_database_reopen(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "assistant.sqlite3"
            connection = connect(path)
            initialize_database(connection)
            UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
            item = ScheduledItemRepository(connection).create(
                user_id="user-1",
                kind="routine",
                spec_text="Every weekday at 8:30, give me a brief.",
                schedule={"kind": "weekdays", "time": "08:30"},
                timezone="Europe/Stockholm",
                next_fire_at=datetime(2026, 7, 14, 6, 30, tzinfo=UTC),
                action={"type": "speak", "text": "Your brief is due."},
            )
            connection.close()

            reopened = connect(path)
            self.addCleanup(reopened.close)
            initialize_database(reopened)

            self.assertEqual(ScheduledItemRepository(reopened).get(item.id), item)

    def test_schedule_tables_are_initialized(self) -> None:
        tables = {
            row["name"]
            for row in self.connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }

        self.assertIn("scheduled_items", tables)
        self.assertIn("queued_tasks", tables)

    def test_existing_scheduled_items_table_gets_project_target_column(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute(
            """
            CREATE TABLE scheduled_items (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                spec_text TEXT NOT NULL,
                schedule TEXT NOT NULL,
                timezone TEXT NOT NULL,
                next_fire_at TEXT,
                action TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                last_fired_at TEXT,
                last_result TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        self.addCleanup(connection.close)

        initialize_database(connection)

        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(scheduled_items)")
        }
        self.assertIn("project_id", columns)

    def test_autopilot_activity_repository_round_trips_records(self) -> None:
        UserRepository(self.connection).upsert(UserRecord(id="user-1", display_name="O"))
        repository = AutopilotActivityRepository(self.connection)

        record = repository.create(
            user_id="user-1",
            task="Tighten the checklist.",
            reason="First unchecked sprint item.",
            files_changed="docs/checklist.md",
            checks_run="python3 -m unittest discover -s tests: OK",
            review_result="No findings.",
            commit_hash="abc1234",
            next_planned_task="Pick the next backlog item.",
        )

        self.assertEqual(
            repository.list_for_user("user-1"),
            [
                AutopilotActivityRecord(
                    id=record.id,
                    user_id="user-1",
                    task="Tighten the checklist.",
                    reason="First unchecked sprint item.",
                    files_changed="docs/checklist.md",
                    checks_run="python3 -m unittest discover -s tests: OK",
                    review_result="No findings.",
                    commit_hash="abc1234",
                    next_planned_task="Pick the next backlog item.",
                )
            ],
        )

    def test_autopilot_activity_survives_database_reopen(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "assistant.sqlite3"
            first_connection = connect(database_path)
            initialize_database(first_connection)
            UserRepository(first_connection).upsert(
                UserRecord(id="user-1", display_name="O")
            )
            AutopilotActivityRepository(first_connection).create(
                user_id="user-1",
                task="Persist the activity log.",
                reason="Autopilot must report from storage.",
            )
            first_connection.close()

            second_connection = connect(database_path)
            initialize_database(second_connection)
            self.addCleanup(second_connection.close)

            records = AutopilotActivityRepository(second_connection).list_for_user(
                "user-1"
            )
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0].task, "Persist the activity log.")

    def test_connect_connection_can_be_used_from_worker_thread(self) -> None:
        connection = connect(":memory:")
        initialize_database(connection)
        self.addCleanup(connection.close)
        errors: list[BaseException] = []

        def write_user() -> None:
            try:
                UserRepository(connection).upsert(
                    UserRecord(id="thread-user", display_name="Thread User")
                )
            except BaseException as error:
                errors.append(error)

        thread = threading.Thread(target=write_user)
        thread.start()
        thread.join()

        if errors:
            raise errors[0]
        self.assertEqual(
            UserRepository(connection).get("thread-user").display_name,
            "Thread User",
        )

    def test_autopilot_permission_grants_default_deny_and_revoke(self) -> None:
        UserRepository(self.connection).upsert(UserRecord(id="user-1", display_name="O"))
        repository = AutopilotPermissionRepository(self.connection)

        self.assertFalse(repository.is_allowed(user_id="user-1", action="push"))

        grant = repository.grant(user_id="user-1", action="push")

        self.assertEqual(grant.status, "active")
        self.assertTrue(repository.is_allowed(user_id="user-1", action="push"))
        self.assertFalse(
            repository.is_allowed(user_id="user-1", action="open_draft_pr")
        )

        revoked = repository.revoke(user_id="user-1", action="push")

        assert revoked is not None
        self.assertEqual(revoked.status, "revoked")
        self.assertFalse(repository.is_allowed(user_id="user-1", action="push"))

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

    def test_connector_repository_stores_global_catalog_metadata(self) -> None:
        UserRepository(self.connection).upsert(UserRecord(id="user-1", display_name="O"))
        repository = ConnectorRepository(self.connection)

        repository.upsert_definition(
            ConnectorDefinitionRecord(
                name="google_calendar",
                display_name="Google Calendar",
                description="Connect and use Google Calendar.",
                auth_type="oauth",
                status="accepted",
                status_message="Official discovery docs matched.",
                source_type="openapi",
                source_locator="https://www.googleapis.com/discovery/v1/apis/calendar/v3/rest",
                verification_status="passed",
                verification_message="Official discovery docs matched.",
            ),
            (
                ServiceAction(
                    name="events.insert",
                    description="Create an event.",
                    requires_approval=True,
                    input_schema_json='{"type":"object"}',
                    risk_level="write",
                    policy_status="allowed",
                    approval_mode="per_call",
                ),
            ),
        )

        definition = repository.list_definitions()[0]
        actions = repository.actions_for("google_calendar")
        self.assertEqual(definition.status, "accepted")
        self.assertEqual(definition.status_message, "Official discovery docs matched.")
        self.assertEqual(definition.source_type, "openapi")
        self.assertEqual(definition.verification_status, "passed")
        self.assertEqual(actions[0].name, "events.insert")
        self.assertTrue(actions[0].requires_approval)
        self.assertEqual(actions[0].input_schema_json, '{"type":"object"}')
        self.assertEqual(actions[0].risk_level, "write")
        self.assertEqual(actions[0].policy_status, "allowed")
        self.assertEqual(actions[0].approval_mode, "per_call")
        self.assertEqual(repository.list_connections_for_user("user-1"), [])

    def test_connector_repository_dedupes_global_definitions_by_name(self) -> None:
        repository = ConnectorRepository(self.connection)

        repository.upsert_definition(
            ConnectorDefinitionRecord(
                name="calendar",
                display_name="Calendar",
                description="Waiting.",
                status="pending",
                status_message="Waiting for official docs.",
            )
        )
        repository.upsert_definition(
            ConnectorDefinitionRecord(
                name="calendar",
                display_name="Calendar",
                description="Accepted.",
                status="accepted",
                status_message="Accepted for connector design.",
            )
        )

        definitions = repository.list_definitions()
        self.assertEqual(len(definitions), 1)
        self.assertEqual(definitions[0].status, "accepted")
        self.assertEqual(definitions[0].status_message, "Accepted for connector design.")


if __name__ == "__main__":
    unittest.main()
