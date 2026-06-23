"""Minimal persistence layer for the assistant server."""

from .database import connect, default_database_path, initialize_database
from .repositories import (
    AssistantSessionRecord,
    AssistantSessionRepository,
    ConnectorConnectionRecord,
    ConnectorDefinitionRecord,
    ConnectorRepository,
    MemoryItemRecord,
    MemoryRepository,
    UserRecord,
    UserRepository,
    WorkerDefinitionRecord,
    WorkerRepository,
)

__all__ = [
    "AssistantSessionRecord",
    "AssistantSessionRepository",
    "ConnectorConnectionRecord",
    "ConnectorDefinitionRecord",
    "ConnectorRepository",
    "MemoryItemRecord",
    "MemoryRepository",
    "UserRecord",
    "UserRepository",
    "WorkerDefinitionRecord",
    "WorkerRepository",
    "connect",
    "default_database_path",
    "initialize_database",
]
