from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import Event, Lock, Thread
from uuid import uuid4

from .session import AssistantResponse, FaceState


@dataclass(frozen=True)
class WorkRunEvent:
    type: str
    message: str
    created_at: str


@dataclass
class WorkRun:
    id: str
    prompt: str
    status: str
    created_at: str
    updated_at: str
    user_id: str | None = None
    events: list[WorkRunEvent] = field(default_factory=list)
    response: AssistantResponse | None = None
    error: str | None = None

    def latest_event(self) -> WorkRunEvent | None:
        return self.events[-1] if self.events else None


class BackgroundWorkManager:
    def __init__(self) -> None:
        self._runs: dict[str, WorkRun] = {}
        self._done_events: dict[str, Event] = {}
        self._lock = Lock()
        self._execution_lock = Lock()

    def start(
        self,
        prompt: str,
        worker: Callable[[], AssistantResponse],
        *,
        user_id: str | None = None,
    ) -> WorkRun:
        return self._start(
            prompt,
            lambda _emit: worker(),
            user_id=user_id,
        )

    def start_with_progress(
        self,
        prompt: str,
        worker: Callable[[Callable[[str], None]], AssistantResponse],
        *,
        user_id: str | None = None,
    ) -> WorkRun:
        return self._start(prompt, worker, user_id=user_id)

    def _start(
        self,
        prompt: str,
        worker: Callable[[Callable[[str], None]], AssistantResponse],
        *,
        user_id: str | None,
    ) -> WorkRun:
        now = timestamp()
        run = WorkRun(
            id=uuid4().hex,
            prompt=prompt,
            status="queued",
            created_at=now,
            updated_at=now,
            user_id=user_id,
            events=[
                WorkRunEvent(
                    type="queued",
                    message="Queued background work.",
                    created_at=now,
                )
            ],
        )
        with self._lock:
            self._runs[run.id] = run
            self._done_events[run.id] = Event()

        thread = Thread(
            target=self._run_worker,
            args=(run.id, worker),
            daemon=True,
            name=f"blob-work-{run.id[:8]}",
        )
        thread.start()
        return run

    def get(self, run_id: str, *, user_id: str | None = None) -> WorkRun | None:
        with self._lock:
            run = self._runs.get(run_id)
            if run is None:
                return None
            if user_id is not None and run.user_id != user_id:
                return None
            return run

    def wait(self, run_id: str, timeout: float | None = None) -> WorkRun | None:
        with self._lock:
            done = self._done_events.get(run_id)
        if done is None or not done.wait(timeout):
            return None
        return self.get(run_id)

    def _run_worker(
        self,
        run_id: str,
        worker: Callable[[Callable[[str], None]], AssistantResponse],
    ) -> None:
        self._append_event(run_id, "running", "Started background work.")
        try:
            with self._execution_lock:
                response = worker(
                    lambda message: self._append_progress_event(run_id, message)
                )
        except Exception as exc:  # pragma: no cover - defensive worker boundary
            response = AssistantResponse(
                face_state=FaceState.ERROR,
                caption="Work failed",
                speech="That background job fell over. I logged the bruise.",
                content=str(exc),
            )
            self._finish(run_id, "failed", response, str(exc))
            return

        # A run that ends in an error response, or that could not execute
        # because a connector is not connected, did not do the work — never
        # report it as succeeded.
        failure_reason = response_failure_reason(response)
        if failure_reason is not None:
            self._finish(run_id, "failed", response, failure_reason)
            return

        self._finish(run_id, "succeeded", response, None)

    def _finish(
        self,
        run_id: str,
        status: str,
        response: AssistantResponse,
        error: str | None,
    ) -> None:
        message = "Background work finished." if status == "succeeded" else "Background work failed."
        event = WorkRunEvent(type=status, message=message, created_at=timestamp())
        with self._lock:
            run = self._runs.get(run_id)
            if run is None:
                return
            run.status = status
            run.updated_at = event.created_at
            run.response = response
            run.error = error
            run.events.append(event)
            done = self._done_events.get(run_id)
            if done is not None:
                done.set()

    def _append_event(self, run_id: str, event_type: str, message: str) -> None:
        event = WorkRunEvent(type=event_type, message=message, created_at=timestamp())
        with self._lock:
            run = self._runs.get(run_id)
            if run is None:
                return
            run.status = event_type
            run.updated_at = event.created_at
            run.events.append(event)

    def _append_progress_event(self, run_id: str, message: str) -> None:
        event = WorkRunEvent(type="progress", message=message, created_at=timestamp())
        with self._lock:
            run = self._runs.get(run_id)
            if run is None:
                return
            run.updated_at = event.created_at
            run.events.append(event)


def response_failure_reason(response: AssistantResponse) -> str | None:
    if response.response_source == "server-autopilot-failed":
        return response.speech or "The autopilot loop failed."
    if response.face_state == FaceState.ERROR:
        return response.speech or "The final response reported an error."
    if response.needs_connect:
        return (
            f"Blocked: the {response.needs_connect} connector is not connected."
        )
    return None


def timestamp() -> str:
    return datetime.now(UTC).isoformat()
