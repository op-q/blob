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
    runtime_for_user: Callable[[str | None], AssistantRuntime]
    live_sessions: LiveSessionManager
    work_runs: BackgroundWorkManager


def create_app(
    runtime: AssistantRuntime | None = None,
    runtime_factory: Callable[[], AssistantRuntime] | None = None,
    runtime_for_user: Callable[[str | None], AssistantRuntime] | None = None,
) -> ApiApplication:
    """Create the API application shell.

    This deliberately avoids a FastAPI dependency until the HTTP boundary is
    needed. When FastAPI is added, this function should remain the composition
    root for API routes, websocket handlers, middleware, and dependencies.
    """

    if runtime_for_user is None:
        if runtime is not None:
            runtime_for_user = lambda _user_id: runtime
        elif runtime_factory is not None:
            runtime_for_user = lambda _user_id: runtime_factory()
        else:
            runtime_for_user = lambda _user_id: AssistantRuntime()

    if runtime_factory is None:
        runtime_factory = lambda: runtime_for_user(None)

    runtime = runtime or runtime_for_user(None)

    return ApiApplication(
        name="assistant-api",
        runtime=runtime,
        runtime_for_user=runtime_for_user,
        live_sessions=LiveSessionManager(runtime_factory=runtime_factory),
        work_runs=BackgroundWorkManager(),
    )
