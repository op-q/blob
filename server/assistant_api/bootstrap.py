from __future__ import annotations

import os

from server.auth.services import EmailOtpAuthService
from server.auth.supabase import SupabaseAuthClient, SupabaseTerminalAuthService
from server.connectors.builtin import default_connectors
from server.connectors.services import ServiceRegistry
from server.reasoning.ollama_provider import OllamaReasoningProvider
from server.reasoning.openai_provider import OpenAIResponsesProvider
from server.storage import (
    ConnectorRepository,
    MemoryRepository,
    TaskRepository,
    UserRecord,
    UserRepository,
    connect,
    initialize_database,
)
from server.storage.postgres import PostgresAssistantRepository, connect_postgres

from .runtime import AssistantRuntime


def build_runtime_from_environment() -> AssistantRuntime:
    reasoning_provider = (
        OllamaReasoningProvider.from_environment()
        or OpenAIResponsesProvider.from_environment()
    )
    local_repositories = build_local_repositories_from_environment()
    (
        memory_repository,
        memory_user_id,
        connector_repository,
        connector_user_id,
    ) = local_repositories[:4]
    task_repository = local_repositories[4] if len(local_repositories) > 4 else None
    task_user_id = local_repositories[5] if len(local_repositories) > 5 else None
    if reasoning_provider is None:
        return AssistantRuntime(
            memory_repository=memory_repository,
            memory_user_id=memory_user_id,
            connector_repository=connector_repository,
            connector_user_id=connector_user_id,
            task_repository=task_repository,
            task_user_id=task_user_id,
        )

    return AssistantRuntime(
        reasoning_provider=reasoning_provider,
        memory_repository=memory_repository,
        memory_user_id=memory_user_id,
        connector_repository=connector_repository,
        connector_user_id=connector_user_id,
        task_repository=task_repository,
        task_user_id=task_user_id,
    )


def build_memory_store_from_environment() -> tuple[MemoryRepository | None, str | None]:
    memory_repository, memory_user_id, *_ = build_local_repositories_from_environment()
    return memory_repository, memory_user_id


def build_local_repositories_from_environment() -> tuple[
    MemoryRepository | None,
    str | None,
    ConnectorRepository | None,
    str | None,
    TaskRepository | None,
    str | None,
]:
    if os.environ.get("ASSISTANT_DISABLE_MEMORY", "").lower() in {"1", "true", "yes"}:
        return None, None, None, None, None, None

    connection = connect()
    initialize_database(connection)
    user_id = os.environ.get("ASSISTANT_LOCAL_USER_ID", "local-terminal")
    UserRepository(connection).upsert(
        UserRecord(
            id=user_id,
            display_name=os.environ.get("ASSISTANT_LOCAL_DISPLAY_NAME", "Local Terminal"),
        )
    )
    connector_repository = ConnectorRepository(connection)
    registry = ServiceRegistry()
    for connector in default_connectors():
        registry.register(connector)
    connector_repository.seed_from_registry(registry)
    return (
        MemoryRepository(connection),
        user_id,
        connector_repository,
        user_id,
        TaskRepository(connection),
        user_id,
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
