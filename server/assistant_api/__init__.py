"""API-facing assistant runtime boundary."""

from .session import AssistantResponse, AssistantSession, TerminalMessage

__all__ = [
    "AssistantResponse",
    "AssistantRuntime",
    "AssistantSession",
    "TerminalMessage",
]


def __getattr__(name: str):
    if name == "AssistantRuntime":
        from .runtime import AssistantRuntime

        return AssistantRuntime

    raise AttributeError(name)
