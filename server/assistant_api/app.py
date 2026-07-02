from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .background_work import BackgroundWorkManager
from .live import LiveSessionManager
from .runtime import AssistantRuntime


@dataclass(frozen=True)
class ApiApplication:
    name: str
    runtime: AssistantRuntime
    live_sessions: LiveSessionManager
    work_runs: BackgroundWorkManager


def create_app(
    runtime: AssistantRuntime | None = None,
    runtime_factory: Callable[[], AssistantRuntime] | None = None,
) -> ApiApplication:
    """Create the API application shell.

    This deliberately avoids a FastAPI dependency until the HTTP boundary is
    needed. When FastAPI is added, this function should remain the composition
    root for API routes, websocket handlers, middleware, and dependencies.
    """

    if runtime_factory is None:
        if runtime is None:
            runtime_factory = AssistantRuntime
        else:
            runtime_factory = lambda: runtime

    runtime = runtime or runtime_factory()

    return ApiApplication(
        name="assistant-api",
        runtime=runtime,
        live_sessions=LiveSessionManager(runtime_factory=runtime_factory),
        work_runs=BackgroundWorkManager(),
    )
