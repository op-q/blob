from __future__ import annotations

from typing import Protocol

from .models import WorkerAvailability, WorkerRequest, WorkerResult


class Worker(Protocol):
    name: str
    description: str

    def availability(self) -> WorkerAvailability:
        """Return safely detectable local readiness without exposing identity data."""

    def run(self, request: WorkerRequest) -> WorkerResult:
        """Run one bounded request and return process-backed evidence."""
