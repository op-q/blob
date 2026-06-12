from __future__ import annotations

from dataclasses import dataclass

from .runtime import AssistantRuntime


@dataclass(frozen=True)
class ApiApplication:
    name: str
    runtime: AssistantRuntime


def create_app(runtime: AssistantRuntime | None = None) -> ApiApplication:
    """Create the API application shell.

    This deliberately avoids a FastAPI dependency until the HTTP boundary is
    needed. When FastAPI is added, this function should remain the composition
    root for API routes, websocket handlers, middleware, and dependencies.
    """

    return ApiApplication(
        name="assistant-api",
        runtime=runtime or AssistantRuntime(),
    )
