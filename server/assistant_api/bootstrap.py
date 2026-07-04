from __future__ import annotations

import os
import sys
from pathlib import Path

from server.auth.services import EmailOtpAuthService
from server.auth.supabase import SupabaseAuthClient, SupabaseTerminalAuthService
from server.connectors.builtin import default_connectors
from server.connectors.services import ServiceRegistry
from server.reasoning.ollama_provider import OllamaReasoningProvider
from server.reasoning.openai_provider import OpenAIResponsesProvider
from server.storage import (
    AutopilotActivityRepository,
    AutopilotPermissionRepository,
    ConnectorRepository,
    MemoryRepository,
    ProjectNoteRepository,
    ProjectRepository,
    TaskRepository,
    UserRecord,
    UserRepository,
    connect,
    initialize_database,
)
from server.storage.postgres import PostgresAssistantRepository, connect_postgres

from .runtime import AssistantRuntime


def load_dotenv() -> None:
    """Load .env from the repo root if present. No external dependencies.

    Both the terminal and the HTTP server call this so server-held secrets like
    BLOB_ENCRYPTION_KEY are available without manual export. Existing environment
    variables always win over .env values.
    """
    env_path = Path(__file__).resolve().parents[2] / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def build_runtime_from_environment(user_id: str | None = None) -> AssistantRuntime:
    reasoning_provider = (
        OllamaReasoningProvider.from_environment()
        or OpenAIResponsesProvider.from_environment()
    )
    if reasoning_provider is not None:
        print(
            f"[blob] reasoning provider: {reasoning_provider.__class__.__name__}",
            file=sys.stderr,
        )
    repos = build_local_repositories_from_environment(user_id=user_id)
    kwargs: dict = {
        "memory_repository": repos[0],
        "memory_user_id": repos[1],
        "connector_repository": repos[2],
        "connector_user_id": repos[3],
        "task_repository": repos[4],
        "task_user_id": repos[5],
        "project_repository": repos[6],
        "project_note_repository": repos[7],
        "project_user_id": repos[8],
        "autopilot_activity_repository": repos[9],
        "autopilot_activity_user_id": repos[10],
        "autopilot_permission_repository": repos[11],
        "autopilot_permission_user_id": repos[12],
        "user_repository": repos[13] if len(repos) > 13 else None,
    }
    # Fall back to a stored codex_cloud key if no env-var reasoning provider.
    # This lets users connect once and have the CLI work on every restart
    # without setting OPENAI_API_KEY in their environment.
    if reasoning_provider is None and repos[2] is not None and repos[3] is not None:
        reasoning_provider = _reasoning_provider_from_stored_key(repos[2], repos[3])
        if reasoning_provider is not None:
            print(
                "[blob] reasoning provider: stored codex_cloud OpenAI key",
                file=sys.stderr,
            )
    if reasoning_provider is not None:
        kwargs["reasoning_provider"] = reasoning_provider
    return AssistantRuntime(**kwargs)


def _reasoning_provider_from_stored_key(
    connector_repo: "ConnectorRepository",
    user_id: str,
) -> "OpenAIResponsesProvider | None":
    """Return an OpenAIResponsesProvider from the stored codex_cloud key, if any."""
    try:
        connection = connector_repo.get_connection(user_id, "codex_cloud")
        if connection is None or not connection.credentials_encrypted:
            return None
        from server.auth.encryption import safe_decrypt_with_salt
        creds = safe_decrypt_with_salt(
            connection.credentials_encrypted,
            connection.credential_salt,
            connection.user_id,
        )
        key = creds.get("key", "").strip()
        if not key:
            return None
        return OpenAIResponsesProvider(api_key=key)
    except Exception:
        return None


def build_memory_store_from_environment() -> tuple[MemoryRepository | None, str | None]:
    repos = build_local_repositories_from_environment()
    return repos[0], repos[1]


def build_local_repositories_from_environment(
    *,
    user_id: str | None = None,
) -> tuple[
    MemoryRepository | None,
    str | None,
    ConnectorRepository | None,
    str | None,
    TaskRepository | None,
    str | None,
    ProjectRepository | None,
    ProjectNoteRepository | None,
    str | None,
    AutopilotActivityRepository | None,
    str | None,
    AutopilotPermissionRepository | None,
    str | None,
    UserRepository | None,
]:
    if os.environ.get("ASSISTANT_DISABLE_MEMORY", "").lower() in {"1", "true", "yes"}:
        return (
            None, None, None, None, None, None, None,
            None, None, None, None, None, None, None,
        )

    connection = connect()
    initialize_database(connection)
    resolved_user_id = user_id or os.environ.get("ASSISTANT_LOCAL_USER_ID", "local-terminal")
    user_repository = UserRepository(connection)
    user_repository.upsert(
        UserRecord(
            id=resolved_user_id,
            display_name=(
                os.environ.get("ASSISTANT_LOCAL_DISPLAY_NAME")
                if user_id is None
                else None
            )
            or ("Local Terminal" if user_id is None else "Blob user"),
        )
    )
    connector_repository = ConnectorRepository(connection)
    registry = ServiceRegistry()
    for connector in default_connectors():
        registry.register(connector)
    connector_repository.seed_from_registry(registry)
    return (
        MemoryRepository(connection),
        resolved_user_id,
        connector_repository,
        resolved_user_id,
        TaskRepository(connection),
        resolved_user_id,
        ProjectRepository(connection),
        ProjectNoteRepository(connection),
        resolved_user_id,
        AutopilotActivityRepository(connection),
        resolved_user_id,
        AutopilotPermissionRepository(connection),
        resolved_user_id,
        user_repository,
    )


def build_auth_service_from_environment() -> EmailOtpAuthService | None:
    supabase_url = os.environ.get("SUPABASE_URL")
    supabase_publishable_key = (
        os.environ.get("SUPABASE_PUBLISHABLE_KEY")
        or os.environ.get("SUPABASE_ANON_KEY")
    )
    database_url = os.environ.get("DATABASE_URL")

    if not supabase_url or not supabase_publishable_key or not database_url:
        return None

    auth_client = SupabaseAuthClient(supabase_url, supabase_publishable_key)
    repository = PostgresAssistantRepository(connect_postgres(database_url))
    return SupabaseTerminalAuthService(auth_client, repository)
