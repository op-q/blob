"""External service connector boundary."""

from .builtin import StaticConnector, default_connectors
from .execution import (
    ConnectorExecution,
    ConnectorExecutionDecision,
    ConnectorExecutionStatus,
    ConnectorExecutor,
    ConnectorPolicyGate,
)
from .notes import InMemoryNotesStore, NoteRecord, NotesConnector, NotesStore
from .services import (
    ServiceAction,
    ServiceConnector,
    ServiceRegistry,
    ServiceRequest,
    ServiceResult,
)
from .web_search import BraveSearchConnector, WebSearchResult

__all__ = [
    "BraveSearchConnector",
    "ConnectorExecution",
    "ConnectorExecutionDecision",
    "ConnectorExecutionStatus",
    "ConnectorExecutor",
    "ConnectorPolicyGate",
    "InMemoryNotesStore",
    "NoteRecord",
    "NotesConnector",
    "NotesStore",
    "ServiceAction",
    "ServiceConnector",
    "ServiceRegistry",
    "ServiceRequest",
    "ServiceResult",
    "StaticConnector",
    "WebSearchResult",
    "default_connectors",
]
