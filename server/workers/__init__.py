"""Bounded local CLI worker adapters.

Workers execute scoped tasks and return evidence. They are not reasoning
providers and never own Blob's permissions, approvals, or final response.
"""

from .base import Worker
from .claude_cli import ClaudeCliWorker
from .codex_cli import CodexCliWorker
from .config import WorkerConfig, WorkerPathPolicy
from .models import (
    WorkerAccessMode,
    WorkerAvailability,
    WorkerRequest,
    WorkerResult,
    WorkerStatus,
)
from .ollama_cli import OllamaCliWorker
from .registry import WorkerRegistry, build_worker_registry

__all__ = [
    "ClaudeCliWorker",
    "CodexCliWorker",
    "OllamaCliWorker",
    "Worker",
    "WorkerAccessMode",
    "WorkerAvailability",
    "WorkerConfig",
    "WorkerPathPolicy",
    "WorkerRegistry",
    "WorkerRequest",
    "WorkerResult",
    "WorkerStatus",
    "build_worker_registry",
]
