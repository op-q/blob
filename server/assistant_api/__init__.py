"""API-facing assistant runtime boundary."""

from .session import AssistantResponse, AssistantSession, TerminalMessage

__all__ = [
    "AssistantResponse",
    "AssistantRuntime",
    "AssistantSession",
    "LiveConversationSession",
    "LiveServerEvent",
    "LiveSessionManager",
    "TerminalMessage",
    "TurnDecision",
    "TurnManager",
]


def __getattr__(name: str):
    if name == "AssistantRuntime":
        from .runtime import AssistantRuntime

        return AssistantRuntime

    if name in {"LiveConversationSession", "LiveServerEvent", "LiveSessionManager"}:
        from .live import LiveConversationSession, LiveServerEvent, LiveSessionManager

        return {
            "LiveConversationSession": LiveConversationSession,
            "LiveServerEvent": LiveServerEvent,
            "LiveSessionManager": LiveSessionManager,
        }[name]

    if name in {"TurnDecision", "TurnManager"}:
        from .turns import TurnDecision, TurnManager

        return {
            "TurnDecision": TurnDecision,
            "TurnManager": TurnManager,
        }[name]

    raise AttributeError(name)
