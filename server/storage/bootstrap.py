from __future__ import annotations

from pathlib import Path

from server.connectors.builtin import default_connectors
from server.connectors.services import ServiceRegistry

from .database import connect, initialize_database
from .repositories import ConnectorRepository


def initialize_app_database(path: str | Path | None = None) -> None:
    connection = connect(path)
    try:
        initialize_database(connection)
        registry = ServiceRegistry()
        for connector in default_connectors():
            registry.register(connector)
        ConnectorRepository(connection).seed_from_registry(registry)
    finally:
        connection.close()

