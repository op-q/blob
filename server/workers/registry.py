from __future__ import annotations

import shutil
from collections.abc import Iterable

from .base import Worker
from .claude_cli import ClaudeCliWorker
from .codex_cli import CodexCliWorker
from .config import WorkerConfig, WorkerPathPolicy
from .models import WorkerAvailability
from .ollama_cli import OllamaCliWorker


class WorkerRegistry:
    def __init__(self, *, default_worker: str = "codex") -> None:
        self.default_worker = default_worker.strip().lower()
        self._workers: dict[str, Worker] = {}

    def register(self, worker: Worker) -> None:
        self._workers[worker.name] = worker

    def get(self, name: str) -> Worker | None:
        return self._workers.get(name.strip().lower())

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._workers))

    def workers(self) -> Iterable[Worker]:
        for name in self.names():
            yield self._workers[name]

    def availability(self) -> tuple[WorkerAvailability, ...]:
        return tuple(worker.availability() for worker in self.workers())

    def select(self, requested_worker: str | None = None) -> Worker | None:
        name = (requested_worker or self.default_worker).strip().lower()
        return self.get(name)


def build_worker_registry(config: WorkerConfig) -> WorkerRegistry:
    path_policy = WorkerPathPolicy(config.allowed_roots)
    registry = WorkerRegistry(default_worker=config.default_worker)
    registry.register(
        CodexCliWorker(
            command=config.codex_command,
            path_policy=path_policy,
            output_limit=config.output_limit,
            executable_finder=shutil.which,
        )
    )
    registry.register(
        ClaudeCliWorker(
            command=config.claude_command,
            path_policy=path_policy,
            output_limit=config.output_limit,
            max_turns=config.claude_max_turns,
            executable_finder=shutil.which,
        )
    )
    registry.register(
        OllamaCliWorker(
            command=config.ollama_worker_command,
            model=config.ollama_worker_model,
            path_policy=path_policy,
            output_limit=config.output_limit,
            executable_finder=shutil.which,
        )
    )
    return registry
