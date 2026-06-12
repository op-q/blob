"""Minimal persistence layer for the assistant server."""

from .database import connect, default_database_path, initialize_database
from .repositories import (
    ConnectorDefinitionRecord,
    ConnectorRepository,
    UserRecord,
    UserRepository,
    WorkerDefinitionRecord,
    WorkerRepository,
)

__all__ = [
    "ConnectorDefinitionRecord",
    "ConnectorRepository",
    "UserRecord",
    "UserRepository",
    "WorkerDefinitionRecord",
    "WorkerRepository",
    "connect",
    "default_database_path",
    "initialize_database",
]

