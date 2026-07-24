from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .background_work import BackgroundWorkManager
from .live import LiveSessionManager
from .runtime import AssistantRuntime
from .scheduler import (
    DeliveryNotifier,
    DeliveryService,
    Scheduler,
    prepare_runtime_delivery,
)


@dataclass(frozen=True)
class ApiApplication:
    name: str
    runtime: AssistantRuntime
    runtime_for_user: Callable[[str | None], AssistantRuntime]
    live_sessions: LiveSessionManager
    work_runs: BackgroundWorkManager
    scheduler: Scheduler | None = None
    deliveries: DeliveryService | None = None
    delivery_notifier: DeliveryNotifier = field(default_factory=DeliveryNotifier)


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

    work_runs = BackgroundWorkManager()
    if runtime_for_user is None:
        if runtime is not None:
            runtime_for_user = lambda _user_id: runtime
        elif runtime_factory is not None:
            runtime_for_user = lambda _user_id: runtime_factory()
        else:
            runtime_for_user = lambda _user_id: AssistantRuntime()

    base_runtime_for_user = runtime_for_user

    def runtime_with_background_dispatch(
        user_id: str | None,
    ) -> AssistantRuntime:
        selected_runtime = base_runtime_for_user(user_id)
        selected_runtime.background_dispatch = work_runs.start_with_progress
        return selected_runtime

    runtime_for_user = runtime_with_background_dispatch
    if runtime is not None:
        runtime.background_dispatch = work_runs.start_with_progress

    runtime_factory = lambda: runtime_for_user(None)

    runtime = runtime or runtime_for_user(None)
    scheduler = None
    deliveries = None
    scheduled_item_repository = getattr(runtime, "scheduled_item_repository", None)
    pending_delivery_repository = getattr(runtime, "pending_delivery_repository", None)
    if scheduled_item_repository is not None and pending_delivery_repository is not None:
        scheduler = Scheduler(
            scheduled_item_repository,
            pending_delivery_repository,
            prepare_delivery=lambda delivery: prepare_runtime_delivery(
                delivery,
                runtime_for_user,
            ),
        )
        deliveries = DeliveryService(
            pending_delivery_repository,
            runtime_for_user,
        )

    return ApiApplication(
        name="assistant-api",
        runtime=runtime,
        runtime_for_user=runtime_for_user,
        live_sessions=LiveSessionManager(runtime_factory=runtime_factory),
        work_runs=work_runs,
        scheduler=scheduler,
        deliveries=deliveries,
    )
