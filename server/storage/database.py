from __future__ import annotations

import os
import sqlite3
from pathlib import Path


SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        display_name TEXT NOT NULL,
        email TEXT,
        current_project_id TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS account_access (
        user_id TEXT PRIMARY KEY,
        role TEXT NOT NULL DEFAULT 'user',
        trial_started_at TEXT,
        trial_ends_at TEXT,
        dormancy_warned_at TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id)
            REFERENCES users (id)
            ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS connector_definitions (
        name TEXT PRIMARY KEY,
        display_name TEXT NOT NULL,
        description TEXT NOT NULL,
        auth_type TEXT NOT NULL DEFAULT 'manual',
        status TEXT NOT NULL DEFAULT 'available',
        status_message TEXT NOT NULL DEFAULT '',
        source_type TEXT NOT NULL DEFAULT 'built_in',
        source_locator TEXT NOT NULL DEFAULT '',
        verification_status TEXT NOT NULL DEFAULT 'trusted',
        verification_message TEXT NOT NULL DEFAULT '',
        metadata_json TEXT NOT NULL DEFAULT '{}',
        icon TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS connector_actions (
        connector_name TEXT NOT NULL,
        name TEXT NOT NULL,
        description TEXT NOT NULL,
        requires_approval INTEGER NOT NULL DEFAULT 0,
        input_schema_json TEXT NOT NULL DEFAULT '{}',
        risk_level TEXT NOT NULL DEFAULT 'read',
        policy_status TEXT NOT NULL DEFAULT 'allowed',
        approval_mode TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (connector_name, name),
        FOREIGN KEY (connector_name)
            REFERENCES connector_definitions (name)
            ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_connector_connections (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        connector_name TEXT NOT NULL,
        project_id TEXT,
        status TEXT NOT NULL DEFAULT 'not_connected',
        external_account_label TEXT,
        credentials_encrypted TEXT,
        credential_salt TEXT,
        connect_url TEXT,
        connected_account_label TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id)
            REFERENCES users (id)
            ON DELETE CASCADE,
        FOREIGN KEY (connector_name)
            REFERENCES connector_definitions (name)
            ON DELETE CASCADE,
        FOREIGN KEY (project_id)
            REFERENCES projects (id)
            ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS assistant_sessions (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        client_kind TEXT NOT NULL DEFAULT 'terminal',
        status TEXT NOT NULL DEFAULT 'active',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id)
            REFERENCES users (id)
            ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS memory_items (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        kind TEXT NOT NULL,
        content TEXT NOT NULL,
        confidence REAL NOT NULL DEFAULT 1.0,
        source TEXT NOT NULL DEFAULT 'user',
        status TEXT NOT NULL DEFAULT 'active',
        metadata_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        last_used_at TEXT,
        UNIQUE (user_id, kind, content),
        FOREIGN KEY (user_id)
            REFERENCES users (id)
            ON DELETE CASCADE
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS memory_items_user_kind_status_idx
    ON memory_items (user_id, kind, status)
    """,
    """
    CREATE TABLE IF NOT EXISTS task_capsules (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        objective TEXT NOT NULL,
        scope TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'active',
        next_action TEXT NOT NULL DEFAULT '',
        blocker TEXT NOT NULL DEFAULT '',
        budget TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id)
            REFERENCES users (id)
            ON DELETE CASCADE
    )
    """,
    """
    CREATE UNIQUE INDEX IF NOT EXISTS task_capsules_one_current_per_user_idx
    ON task_capsules (user_id)
    WHERE status IN ('active', 'paused', 'blocked')
    """,
    """
    CREATE TABLE IF NOT EXISTS task_run_entries (
        id TEXT PRIMARY KEY,
        task_id TEXT NOT NULL,
        summary TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (task_id)
            REFERENCES task_capsules (id)
            ON DELETE CASCADE
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS task_run_entries_task_created_idx
    ON task_run_entries (task_id, created_at)
    """,
    """
    CREATE TABLE IF NOT EXISTS scheduled_items (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        project_id TEXT,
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
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id)
            REFERENCES users (id)
            ON DELETE CASCADE,
        FOREIGN KEY (project_id)
            REFERENCES projects (id)
            ON DELETE SET NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS scheduled_items_due_idx
    ON scheduled_items (status, next_fire_at)
    """,
    """
    CREATE TABLE IF NOT EXISTS queued_tasks (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        project_id TEXT,
        title TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'queued'
            CHECK (status IN ('queued', 'scheduled', 'done', 'cancelled')),
        scheduled_item_id TEXT UNIQUE,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id)
            REFERENCES users (id)
            ON DELETE CASCADE,
        FOREIGN KEY (project_id)
            REFERENCES projects (id)
            ON DELETE SET NULL,
        FOREIGN KEY (scheduled_item_id)
            REFERENCES scheduled_items (id)
            ON DELETE SET NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS queued_tasks_user_status_created_idx
    ON queued_tasks (user_id, status, created_at)
    """,
    """
    CREATE INDEX IF NOT EXISTS queued_tasks_project_status_created_idx
    ON queued_tasks (project_id, status, created_at)
    """,
    """
    CREATE TABLE IF NOT EXISTS pending_deliveries (
        id TEXT PRIMARY KEY,
        scheduled_item_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        scheduled_for TEXT NOT NULL,
        payload TEXT NOT NULL DEFAULT '{}',
        status TEXT NOT NULL DEFAULT 'pending',
        delivery_status TEXT NOT NULL DEFAULT 'pending',
        attempts INTEGER NOT NULL DEFAULT 0,
        run_after TEXT NOT NULL,
        last_error TEXT NOT NULL DEFAULT '',
        claimed_at TEXT,
        delivered_at TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE (scheduled_item_id, scheduled_for),
        FOREIGN KEY (scheduled_item_id)
            REFERENCES scheduled_items (id)
            ON DELETE CASCADE,
        FOREIGN KEY (user_id)
            REFERENCES users (id)
            ON DELETE CASCADE
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS pending_deliveries_jobs_idx
    ON pending_deliveries (status, run_after)
    """,
    """
    CREATE INDEX IF NOT EXISTS pending_deliveries_user_status_idx
    ON pending_deliveries (user_id, delivery_status, created_at)
    """,
    """
    CREATE TABLE IF NOT EXISTS autopilot_activity_log (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        task TEXT NOT NULL,
        reason TEXT NOT NULL DEFAULT '',
        files_changed TEXT NOT NULL DEFAULT '',
        checks_run TEXT NOT NULL DEFAULT '',
        review_result TEXT NOT NULL DEFAULT '',
        commit_hash TEXT NOT NULL DEFAULT '',
        push_pr_link TEXT NOT NULL DEFAULT '',
        next_planned_task TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id)
            REFERENCES users (id)
            ON DELETE CASCADE
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS autopilot_activity_user_created_idx
    ON autopilot_activity_log (user_id, created_at)
    """,
    """
    CREATE TABLE IF NOT EXISTS autopilot_permission_grants (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        action TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE (user_id, action),
        FOREIGN KEY (user_id)
            REFERENCES users (id)
            ON DELETE CASCADE
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS autopilot_permission_user_status_idx
    ON autopilot_permission_grants (user_id, status)
    """,
    """
    CREATE TABLE IF NOT EXISTS worker_definitions (
        name TEXT PRIMARY KEY,
        connector_name TEXT,
        description TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'draft',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (connector_name)
            REFERENCES connector_definitions (name)
            ON DELETE SET NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS projects (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'active',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id)
            REFERENCES users (id)
            ON DELETE CASCADE
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS projects_user_status_idx
    ON projects (user_id, status)
    """,
    """
    CREATE TABLE IF NOT EXISTS project_connectors (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        connector_name TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'connected',
        config_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE (project_id, connector_name),
        FOREIGN KEY (project_id)
            REFERENCES projects (id)
            ON DELETE CASCADE,
        FOREIGN KEY (connector_name)
            REFERENCES connector_definitions (name)
            ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS project_notes (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        title TEXT NOT NULL,
        body TEXT NOT NULL DEFAULT '',
        tags TEXT NOT NULL DEFAULT '[]',
        status TEXT NOT NULL DEFAULT 'active',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (project_id)
            REFERENCES projects (id)
            ON DELETE CASCADE,
        FOREIGN KEY (user_id)
            REFERENCES users (id)
            ON DELETE CASCADE
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS project_notes_project_status_idx
    ON project_notes (project_id, status)
    """,
    """
    CREATE TABLE IF NOT EXISTS worker_jobs (
        id TEXT PRIMARY KEY,
        worker_name TEXT NOT NULL,
        user_id TEXT,
        status TEXT NOT NULL DEFAULT 'queued',
        input_json TEXT NOT NULL DEFAULT '{}',
        result_json TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (worker_name)
            REFERENCES worker_definitions (name)
            ON DELETE CASCADE,
        FOREIGN KEY (user_id)
            REFERENCES users (id)
            ON DELETE SET NULL
    )
    """,
)


def default_database_path() -> Path:
    return Path(os.environ.get("ASSISTANT_DB_PATH", "data/assistant.sqlite3"))


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    database_path = Path(path) if path is not None else default_database_path()
    if str(database_path) != ":memory:":
        database_path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(database_path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(connection: sqlite3.Connection) -> None:
    with connection:
        for statement in SCHEMA_STATEMENTS:
            connection.execute(statement)
        ensure_column(
            connection,
            table_name="connector_definitions",
            column_name="status_message",
            definition="TEXT NOT NULL DEFAULT ''",
        )
        ensure_column(
            connection,
            table_name="users",
            column_name="current_project_id",
            definition="TEXT",
        )
        ensure_column(
            connection,
            table_name="scheduled_items",
            column_name="project_id",
            definition="TEXT",
        )
        ensure_column(
            connection,
            table_name="account_access",
            column_name="trial_started_at",
            definition="TEXT",
        )
        ensure_column(
            connection,
            table_name="account_access",
            column_name="dormancy_warned_at",
            definition="TEXT",
        )
        ensure_column(
            connection,
            table_name="connector_definitions",
            column_name="source_type",
            definition="TEXT NOT NULL DEFAULT 'built_in'",
        )
        ensure_column(
            connection,
            table_name="connector_definitions",
            column_name="source_locator",
            definition="TEXT NOT NULL DEFAULT ''",
        )
        ensure_column(
            connection,
            table_name="connector_definitions",
            column_name="verification_status",
            definition="TEXT NOT NULL DEFAULT 'trusted'",
        )
        ensure_column(
            connection,
            table_name="connector_definitions",
            column_name="verification_message",
            definition="TEXT NOT NULL DEFAULT ''",
        )
        ensure_column(
            connection,
            table_name="connector_definitions",
            column_name="metadata_json",
            definition="TEXT NOT NULL DEFAULT '{}'",
        )
        ensure_column(
            connection,
            table_name="connector_actions",
            column_name="input_schema_json",
            definition="TEXT NOT NULL DEFAULT '{}'",
        )
        ensure_column(
            connection,
            table_name="connector_actions",
            column_name="risk_level",
            definition="TEXT NOT NULL DEFAULT 'read'",
        )
        ensure_column(
            connection,
            table_name="connector_actions",
            column_name="policy_status",
            definition="TEXT NOT NULL DEFAULT 'allowed'",
        )
        ensure_column(
            connection,
            table_name="connector_actions",
            column_name="approval_mode",
            definition="TEXT NOT NULL DEFAULT ''",
        )
        ensure_column(
            connection,
            table_name="user_connector_connections",
            column_name="credentials_encrypted",
            definition="TEXT",
        )
        ensure_column(
            connection,
            table_name="user_connector_connections",
            column_name="credential_salt",
            definition="TEXT",
        )
        ensure_column(
            connection,
            table_name="user_connector_connections",
            column_name="connect_url",
            definition="TEXT",
        )
        ensure_column(
            connection,
            table_name="user_connector_connections",
            column_name="connected_account_label",
            definition="TEXT",
        )
        ensure_project_scoped_connector_connections(connection)


def ensure_column(
    connection: sqlite3.Connection,
    *,
    table_name: str,
    column_name: str,
    definition: str,
) -> None:
    columns = {
        row["name"] if isinstance(row, sqlite3.Row) else row[1]
        for row in connection.execute(f"PRAGMA table_info({table_name})").fetchall()
    }
    if column_name in columns:
        return

    connection.execute(
        f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}"
    )


def ensure_project_scoped_connector_connections(
    connection: sqlite3.Connection,
) -> None:
    columns = {
        row["name"] if isinstance(row, sqlite3.Row) else row[1]
        for row in connection.execute(
            "PRAGMA table_info(user_connector_connections)"
        ).fetchall()
    }
    legacy_unique = False
    for index in connection.execute(
        "PRAGMA index_list(user_connector_connections)"
    ).fetchall():
        unique = index["unique"] if isinstance(index, sqlite3.Row) else index[2]
        origin = index["origin"] if isinstance(index, sqlite3.Row) else index[3]
        if not unique or origin != "u":
            continue
        index_name = index["name"] if isinstance(index, sqlite3.Row) else index[1]
        index_columns = [
            row["name"] if isinstance(row, sqlite3.Row) else row[2]
            for row in connection.execute(
                f"PRAGMA index_info({index_name})"
            ).fetchall()
        ]
        if index_columns == ["user_id", "connector_name"]:
            legacy_unique = True
            break

    if legacy_unique:
        project_expression = "project_id" if "project_id" in columns else "NULL"
        connection.execute(
            """
            CREATE TABLE user_connector_connections_scoped (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                connector_name TEXT NOT NULL,
                project_id TEXT,
                status TEXT NOT NULL DEFAULT 'not_connected',
                external_account_label TEXT,
                credentials_encrypted TEXT,
                credential_salt TEXT,
                connect_url TEXT,
                connected_account_label TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id)
                    REFERENCES users (id)
                    ON DELETE CASCADE,
                FOREIGN KEY (connector_name)
                    REFERENCES connector_definitions (name)
                    ON DELETE CASCADE,
                FOREIGN KEY (project_id)
                    REFERENCES projects (id)
                    ON DELETE CASCADE
            )
            """
        )
        connection.execute(
            f"""
            INSERT INTO user_connector_connections_scoped
                (
                    id, user_id, connector_name, project_id, status,
                    external_account_label, credentials_encrypted,
                    credential_salt, connect_url, connected_account_label,
                    created_at, updated_at
                )
            SELECT
                id, user_id, connector_name, {project_expression}, status,
                external_account_label, credentials_encrypted,
                credential_salt, connect_url, connected_account_label,
                created_at, updated_at
            FROM user_connector_connections
            """
        )
        connection.execute("DROP TABLE user_connector_connections")
        connection.execute(
            "ALTER TABLE user_connector_connections_scoped "
            "RENAME TO user_connector_connections"
        )

    ensure_column(
        connection,
        table_name="user_connector_connections",
        column_name="project_id",
        definition="TEXT REFERENCES projects (id) ON DELETE CASCADE",
    )
    connection.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS user_connector_connections_scope_idx
        ON user_connector_connections (
            user_id,
            connector_name,
            COALESCE(project_id, '')
        )
        """
    )
