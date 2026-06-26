from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from uuid import uuid4

from server.connectors.services import ServiceAction, ServiceConnector, ServiceRegistry


@dataclass(frozen=True)
class UserRecord:
    id: str
    display_name: str
    email: str | None = None


@dataclass(frozen=True)
class ConnectorDefinitionRecord:
    name: str
    display_name: str
    description: str
    auth_type: str = "manual"
    status: str = "available"
    status_message: str = ""
    source_type: str = "built_in"
    source_locator: str = ""
    verification_status: str = "trusted"
    verification_message: str = ""
    icon: str | None = None


@dataclass(frozen=True)
class ConnectorConnectionRecord:
    id: str
    user_id: str
    connector_name: str
    status: str = "not_connected"
    external_account_label: str | None = None


@dataclass(frozen=True)
class WorkerDefinitionRecord:
    name: str
    description: str
    connector_name: str | None = None
    status: str = "draft"


@dataclass(frozen=True)
class AssistantSessionRecord:
    id: str
    user_id: str
    client_kind: str = "terminal"
    status: str = "active"


@dataclass(frozen=True)
class MemoryItemRecord:
    id: str
    user_id: str
    kind: str
    content: str
    confidence: float = 1.0
    source: str = "user"
    status: str = "active"


@dataclass(frozen=True)
class TaskCapsuleRecord:
    id: str
    user_id: str
    objective: str
    scope: str = ""
    status: str = "active"
    next_action: str = ""
    blocker: str = ""
    budget: str = ""


@dataclass(frozen=True)
class TaskRunEntryRecord:
    id: str
    task_id: str
    summary: str


class UserRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def upsert(self, user: UserRecord) -> None:
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO users (id, display_name, email)
                VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    display_name = excluded.display_name,
                    email = excluded.email,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (user.id, user.display_name, user.email),
            )

    def get(self, user_id: str) -> UserRecord | None:
        row = self.connection.execute(
            "SELECT id, display_name, email FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            return None

        return UserRecord(
            id=row["id"],
            display_name=row["display_name"],
            email=row["email"],
        )


class ConnectorRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def upsert_definition(
        self,
        connector: ConnectorDefinitionRecord,
        actions: tuple[ServiceAction, ...] = (),
    ) -> None:
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO connector_definitions
                    (
                        name, display_name, description, auth_type, status,
                        status_message, source_type, source_locator,
                        verification_status, verification_message, icon
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    display_name = excluded.display_name,
                    description = excluded.description,
                    auth_type = excluded.auth_type,
                    status = excluded.status,
                    status_message = excluded.status_message,
                    source_type = excluded.source_type,
                    source_locator = excluded.source_locator,
                    verification_status = excluded.verification_status,
                    verification_message = excluded.verification_message,
                    icon = excluded.icon,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    connector.name,
                    connector.display_name,
                    connector.description,
                    connector.auth_type,
                    connector.status,
                    connector.status_message,
                    connector.source_type,
                    connector.source_locator,
                    connector.verification_status,
                    connector.verification_message,
                    connector.icon,
                ),
            )
            self.connection.execute(
                "DELETE FROM connector_actions WHERE connector_name = ?",
                (connector.name,),
            )
            self.connection.executemany(
                """
                INSERT INTO connector_actions
                    (
                        connector_name, name, description, requires_approval,
                        input_schema_json, risk_level, policy_status,
                        approval_mode
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        connector.name,
                        action.name,
                        action.description,
                        int(action.requires_approval),
                        action.input_schema_json,
                        action.risk_level or risk_level_for_action(action),
                        action.policy_status,
                        action.approval_mode or approval_mode_for_action(action),
                    )
                    for action in actions
                ],
            )

    def seed_from_registry(self, registry: ServiceRegistry) -> None:
        for connector in registry.all():
            self.upsert_from_connector(connector)

    def upsert_from_connector(self, connector: ServiceConnector) -> None:
        self.upsert_definition(
            ConnectorDefinitionRecord(
                name=connector.name,
                display_name=f"{connector.name.replace('_', ' ').title()} Connector",
                description=f"Connect and use {connector.name}.",
                auth_type=auth_type_for_connector(connector.name),
                icon=connector.name,
            ),
            connector.actions,
        )

    def list_definitions(self) -> list[ConnectorDefinitionRecord]:
        rows = self.connection.execute(
            """
            SELECT
                name, display_name, description, auth_type, status,
                status_message, source_type, source_locator, verification_status,
                verification_message, icon
            FROM connector_definitions
            ORDER BY name
            """
        ).fetchall()
        return [
            ConnectorDefinitionRecord(
                name=row["name"],
                display_name=row["display_name"],
                description=row["description"],
                auth_type=row["auth_type"],
                status=row["status"],
                status_message=row["status_message"],
                source_type=row["source_type"],
                source_locator=row["source_locator"],
                verification_status=row["verification_status"],
                verification_message=row["verification_message"],
                icon=row["icon"],
            )
            for row in rows
        ]

    def actions_for(self, connector_name: str) -> list[ServiceAction]:
        rows = self.connection.execute(
            """
            SELECT
                name, description, requires_approval, input_schema_json,
                risk_level, policy_status, approval_mode
            FROM connector_actions
            WHERE connector_name = ?
            ORDER BY name
            """,
            (connector_name,),
        ).fetchall()
        return [
            ServiceAction(
                name=row["name"],
                description=row["description"],
                requires_approval=bool(row["requires_approval"]),
                input_schema_json=row["input_schema_json"],
                risk_level=row["risk_level"],
                policy_status=row["policy_status"],
                approval_mode=row["approval_mode"],
            )
            for row in rows
        ]

    def create_connection(
        self,
        user_id: str,
        connector_name: str,
        status: str = "not_connected",
        external_account_label: str | None = None,
    ) -> str:
        connection_id = str(uuid4())
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO user_connector_connections
                    (id, user_id, connector_name, status, external_account_label)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id, connector_name) DO UPDATE SET
                    status = excluded.status,
                    external_account_label = excluded.external_account_label,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    connection_id,
                    user_id,
                    connector_name,
                    status,
                    external_account_label,
                ),
        )
        stored_connection = self.get_connection(user_id, connector_name)
        if stored_connection is None:
            return connection_id

        return stored_connection.id

    def get_connection(
        self,
        user_id: str,
        connector_name: str,
    ) -> ConnectorConnectionRecord | None:
        row = self.connection.execute(
            """
            SELECT id, user_id, connector_name, status, external_account_label
            FROM user_connector_connections
            WHERE user_id = ? AND connector_name = ?
            """,
            (user_id, connector_name),
        ).fetchone()
        if row is None:
            return None

        return connector_connection_from_row(row)

    def list_connections_for_user(
        self,
        user_id: str,
        *,
        status: str | None = None,
    ) -> list[ConnectorConnectionRecord]:
        if status is None:
            rows = self.connection.execute(
                """
                SELECT id, user_id, connector_name, status, external_account_label
                FROM user_connector_connections
                WHERE user_id = ?
                ORDER BY connector_name
                """,
                (user_id,),
            ).fetchall()
        else:
            rows = self.connection.execute(
                """
                SELECT id, user_id, connector_name, status, external_account_label
                FROM user_connector_connections
                WHERE user_id = ? AND status = ?
                ORDER BY connector_name
                """,
                (user_id, status),
            ).fetchall()

        return [connector_connection_from_row(row) for row in rows]

    def connected_service_names(self, user_id: str) -> set[str]:
        return {
            connection.connector_name
            for connection in self.list_connections_for_user(
                user_id,
                status="connected",
            )
        }


class AssistantSessionRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def create(
        self,
        user_id: str,
        client_kind: str = "terminal",
        status: str = "active",
    ) -> AssistantSessionRecord:
        session = AssistantSessionRecord(
            id=str(uuid4()),
            user_id=user_id,
            client_kind=client_kind,
            status=status,
        )
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO assistant_sessions (id, user_id, client_kind, status)
                VALUES (?, ?, ?, ?)
                """,
                (session.id, session.user_id, session.client_kind, session.status),
            )
        return session

    def get(self, session_id: str) -> AssistantSessionRecord | None:
        row = self.connection.execute(
            """
            SELECT id, user_id, client_kind, status
            FROM assistant_sessions
            WHERE id = ?
            """,
            (session_id,),
        ).fetchone()
        if row is None:
            return None

        return AssistantSessionRecord(
            id=row["id"],
            user_id=row["user_id"],
            client_kind=row["client_kind"],
            status=row["status"],
        )


class MemoryRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def upsert(
        self,
        user_id: str,
        kind: str,
        content: str,
        confidence: float = 1.0,
        source: str = "user",
    ) -> MemoryItemRecord:
        memory_id = str(uuid4())
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO memory_items
                    (id, user_id, kind, content, confidence, source)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, kind, content) DO UPDATE SET
                    confidence = max(memory_items.confidence, excluded.confidence),
                    source = excluded.source,
                    status = 'active',
                    updated_at = CURRENT_TIMESTAMP
                """,
                (memory_id, user_id, kind, content, confidence, source),
            )

        row = self.connection.execute(
            """
            SELECT id, user_id, kind, content, confidence, source, status
            FROM memory_items
            WHERE user_id = ? AND kind = ? AND content = ?
            """,
            (user_id, kind, content),
        ).fetchone()
        return memory_item_from_row(row)

    def list_for_user(
        self,
        user_id: str,
        *,
        status: str = "active",
    ) -> list[MemoryItemRecord]:
        rows = self.connection.execute(
            """
            SELECT id, user_id, kind, content, confidence, source, status
            FROM memory_items
            WHERE user_id = ? AND status = ?
            ORDER BY updated_at DESC, created_at DESC
            """,
            (user_id, status),
        ).fetchall()
        return [memory_item_from_row(row) for row in rows]

    def search_for_user(
        self,
        user_id: str,
        query: str,
        *,
        limit: int = 8,
    ) -> list[MemoryItemRecord]:
        pattern = f"%{query.strip()}%"
        rows = self.connection.execute(
            """
            SELECT id, user_id, kind, content, confidence, source, status
            FROM memory_items
            WHERE user_id = ?
              AND status = 'active'
              AND (content LIKE ? OR kind LIKE ?)
            ORDER BY updated_at DESC, created_at DESC
            LIMIT ?
            """,
            (user_id, pattern, pattern, limit),
        ).fetchall()
        return [memory_item_from_row(row) for row in rows]

    def mark_used(self, memory_id: str) -> None:
        with self.connection:
            self.connection.execute(
                """
                UPDATE memory_items
                SET last_used_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (memory_id,),
            )

    def forget_for_user(self, user_id: str, query: str) -> list[MemoryItemRecord]:
        normalized_query = query.strip()
        if not normalized_query:
            return []

        pattern = f"%{normalized_query}%"
        rows = self.connection.execute(
            """
            SELECT id, user_id, kind, content, confidence, source, status
            FROM memory_items
            WHERE user_id = ?
              AND status = 'active'
              AND (id = ? OR id LIKE ? OR content LIKE ? OR kind LIKE ?)
            ORDER BY updated_at DESC, created_at DESC
            """,
            (
                user_id,
                normalized_query,
                f"{normalized_query}%",
                pattern,
                pattern,
            ),
        ).fetchall()
        records = [memory_item_from_row(row) for row in rows]
        if not records:
            return []

        with self.connection:
            self.connection.executemany(
                """
                UPDATE memory_items
                SET status = 'archived',
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                [(record.id,) for record in records],
            )

        return records


CURRENT_TASK_STATUSES = ("active", "paused", "blocked")


class TaskRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def create_current(
        self,
        *,
        user_id: str,
        objective: str,
        scope: str = "",
        next_action: str = "",
        budget: str = "",
    ) -> TaskCapsuleRecord:
        task = TaskCapsuleRecord(
            id=str(uuid4()),
            user_id=user_id,
            objective=objective.strip(),
            scope=scope.strip(),
            next_action=next_action.strip(),
            budget=budget.strip(),
        )
        with self.connection:
            self.connection.execute(
                """
                UPDATE task_capsules
                SET status = 'stopped',
                    updated_at = CURRENT_TIMESTAMP
                WHERE user_id = ?
                  AND status IN ('active', 'paused', 'blocked')
                """,
                (user_id,),
            )
            self.connection.execute(
                """
                INSERT INTO task_capsules
                    (
                        id, user_id, objective, scope, status, next_action,
                        blocker, budget
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task.id,
                    task.user_id,
                    task.objective,
                    task.scope,
                    task.status,
                    task.next_action,
                    task.blocker,
                    task.budget,
                ),
            )

        return task

    def get_current(self, user_id: str) -> TaskCapsuleRecord | None:
        row = self.connection.execute(
            """
            SELECT
                id, user_id, objective, scope, status, next_action, blocker,
                budget
            FROM task_capsules
            WHERE user_id = ?
              AND status IN ('active', 'paused', 'blocked')
            ORDER BY updated_at DESC, created_at DESC
            LIMIT 1
            """,
            (user_id,),
        ).fetchone()
        if row is None:
            return None

        return task_capsule_from_row(row)

    def get(self, task_id: str) -> TaskCapsuleRecord | None:
        row = self.connection.execute(
            """
            SELECT
                id, user_id, objective, scope, status, next_action, blocker,
                budget
            FROM task_capsules
            WHERE id = ?
            """,
            (task_id,),
        ).fetchone()
        if row is None:
            return None

        return task_capsule_from_row(row)

    def update_current(
        self,
        *,
        user_id: str,
        scope: str | None = None,
        status: str | None = None,
        next_action: str | None = None,
        blocker: str | None = None,
        budget: str | None = None,
    ) -> TaskCapsuleRecord | None:
        current = self.get_current(user_id)
        if current is None:
            return None

        updated = TaskCapsuleRecord(
            id=current.id,
            user_id=current.user_id,
            objective=current.objective,
            scope=current.scope if scope is None else scope.strip(),
            status=current.status if status is None else status.strip(),
            next_action=(
                current.next_action if next_action is None else next_action.strip()
            ),
            blocker=current.blocker if blocker is None else blocker.strip(),
            budget=current.budget if budget is None else budget.strip(),
        )
        with self.connection:
            self.connection.execute(
                """
                UPDATE task_capsules
                SET scope = ?,
                    status = ?,
                    next_action = ?,
                    blocker = ?,
                    budget = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    updated.scope,
                    updated.status,
                    updated.next_action,
                    updated.blocker,
                    updated.budget,
                    updated.id,
                ),
            )

        return self.get(updated.id)

    def add_run_entry(
        self,
        *,
        task_id: str,
        summary: str,
    ) -> TaskRunEntryRecord:
        entry = TaskRunEntryRecord(
            id=str(uuid4()),
            task_id=task_id,
            summary=summary.strip(),
        )
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO task_run_entries (id, task_id, summary)
                VALUES (?, ?, ?)
                """,
                (entry.id, entry.task_id, entry.summary),
            )
        return entry

    def list_run_entries(
        self,
        task_id: str,
        *,
        limit: int = 5,
    ) -> list[TaskRunEntryRecord]:
        rows = self.connection.execute(
            """
            SELECT id, task_id, summary
            FROM task_run_entries
            WHERE task_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (task_id, limit),
        ).fetchall()
        return [task_run_entry_from_row(row) for row in rows]


class WorkerRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def upsert_definition(self, worker: WorkerDefinitionRecord) -> None:
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO worker_definitions
                    (name, connector_name, description, status)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    connector_name = excluded.connector_name,
                    description = excluded.description,
                    status = excluded.status,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    worker.name,
                    worker.connector_name,
                    worker.description,
                    worker.status,
                ),
            )

    def list_definitions(self) -> list[WorkerDefinitionRecord]:
        rows = self.connection.execute(
            """
            SELECT name, connector_name, description, status
            FROM worker_definitions
            ORDER BY name
            """
        ).fetchall()
        return [
            WorkerDefinitionRecord(
                name=row["name"],
                connector_name=row["connector_name"],
                description=row["description"],
                status=row["status"],
            )
            for row in rows
        ]


def auth_type_for_connector(connector_name: str) -> str:
    if connector_name in {"github", "calendar"}:
        return "oauth"
    if connector_name == "web_search":
        return "api_key"
    return "manual"


def memory_item_from_row(row: sqlite3.Row) -> MemoryItemRecord:
    return MemoryItemRecord(
        id=row["id"],
        user_id=row["user_id"],
        kind=row["kind"],
        content=row["content"],
        confidence=float(row["confidence"]),
        source=row["source"],
        status=row["status"],
    )


def connector_connection_from_row(row: sqlite3.Row) -> ConnectorConnectionRecord:
    return ConnectorConnectionRecord(
        id=row["id"],
        user_id=row["user_id"],
        connector_name=row["connector_name"],
        status=row["status"],
        external_account_label=row["external_account_label"],
    )


def task_capsule_from_row(row: sqlite3.Row) -> TaskCapsuleRecord:
    return TaskCapsuleRecord(
        id=row["id"],
        user_id=row["user_id"],
        objective=row["objective"],
        scope=row["scope"],
        status=row["status"],
        next_action=row["next_action"],
        blocker=row["blocker"],
        budget=row["budget"],
    )


def task_run_entry_from_row(row: sqlite3.Row) -> TaskRunEntryRecord:
    return TaskRunEntryRecord(
        id=row["id"],
        task_id=row["task_id"],
        summary=row["summary"],
    )


def risk_level_for_action(action: ServiceAction) -> str:
    if action.requires_approval:
        return "write"

    return "read"


def approval_mode_for_action(action: ServiceAction) -> str:
    if action.requires_approval:
        return "per_call"

    return "none"
