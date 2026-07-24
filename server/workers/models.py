from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path


class WorkerAccessMode(StrEnum):
    INSPECT = "inspect"
    EDIT = "edit"
    EXECUTE = "execute"


class WorkerStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    UNAVAILABLE = "unavailable"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class WorkerRequest:
    task: str
    working_directory: Path
    access_mode: WorkerAccessMode
    timeout_seconds: int
    context: str = ""
    requested_worker: str | None = None


@dataclass(frozen=True)
class WorkerResult:
    worker: str
    status: WorkerStatus
    summary: str
    stdout: str
    stderr: str
    exit_code: int | None
    files_changed: tuple[str, ...]
    command_display: tuple[str, ...]
    started_at: datetime
    finished_at: datetime

    @property
    def succeeded(self) -> bool:
        return self.status == WorkerStatus.SUCCEEDED


@dataclass(frozen=True)
class WorkerAvailability:
    worker: str
    available: bool
    installed: bool
    authenticated: bool | None
    detail: str
