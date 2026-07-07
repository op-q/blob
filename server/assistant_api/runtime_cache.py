from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from threading import Lock

from .runtime import AssistantRuntime


def cached_runtime_provider(
    build: Callable[[str | None], AssistantRuntime],
    max_entries: int = 32,
) -> Callable[[str | None], AssistantRuntime]:
    """Return an in-process per-user runtime cache.

    HTTP requests must share one runtime per user so conversation history,
    current project, and pending flows survive across turns. An in-process cache
    is acceptable while the API runs single-process.
    """
    runtimes: OrderedDict[str | None, AssistantRuntime] = OrderedDict()
    lock = Lock()

    def runtime_for_user(user_id: str | None) -> AssistantRuntime:
        with lock:
            runtime = runtimes.get(user_id)
            if runtime is not None:
                runtimes.move_to_end(user_id)
                return runtime

            runtime = build(user_id)
            runtimes[user_id] = runtime
            if len(runtimes) > max_entries:
                runtimes.popitem(last=False)
            return runtime

    return runtime_for_user
