from __future__ import annotations

from pathlib import Path

from server.connectors.builtin import default_connectors
from server.connectors.services import ServiceRegistry

from .database import connect, initialize_database
from .repositories import (
    ConnectorRepository,
    WorkerDefinitionRecord,
    WorkerRepository,
)


def initialize_app_database(path: str | Path | None = None) -> None:
    connection = connect(path)
    try:
        initialize_database(connection)
        registry = ServiceRegistry()
        for connector in default_connectors():
            registry.register(connector)
        ConnectorRepository(connection).seed_from_registry(registry)
        seed_worker_definitions(WorkerRepository(connection))
    finally:
        connection.close()


def seed_worker_definitions(repository: WorkerRepository) -> None:
    definitions = (
        WorkerDefinitionRecord(
            name="codex",
            description="OpenAI Codex CLI worker.",
            status="available",
        ),
        WorkerDefinitionRecord(
            name="claude",
            description="Anthropic Claude Code CLI worker.",
            status="available",
        ),
        WorkerDefinitionRecord(
            name="ollama",
            description="Optional inspect-only local Ollama coding worker.",
            status="optional",
        ),
    )
    for definition in definitions:
        repository.upsert_definition(definition)
