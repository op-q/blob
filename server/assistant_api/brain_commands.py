from __future__ import annotations

from server.reasoning.models import ReasoningProvider

from .session import AssistantResponse, FaceState


SUPPORTED_BRAIN_PROVIDERS = ("offline", "ollama", "openai", "anthropic")


def respond_to_brain_command(
    command: str,
    *,
    reasoning_provider: ReasoningProvider,
    configured_selection: str,
) -> AssistantResponse | None:
    normalized = command.strip().lower()
    if normalized not in {"/brain", "/brain status"} and not normalized.startswith(
        "/brain "
    ):
        return None

    if normalized in {"/brain", "/brain status"}:
        selection = configured_selection or "automatic fallback"
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Brain",
            speech="Brain checked. Still mine; the engine is replaceable.",
            content=(
                f"Active provider: {reasoning_provider.name}\n"
                f"Configured selection: {selection}\n"
                "Supported: offline, ollama, openai, anthropic"
            ),
        )

    requested = normalized.removeprefix("/brain ").strip()
    if requested not in SUPPORTED_BRAIN_PROVIDERS:
        return AssistantResponse(
            face_state=FaceState.CONFUSED,
            caption="Brain",
            speech=(
                "Unknown brain provider. Use offline, ollama, openai, or anthropic."
            ),
        )
    if configured_selection == requested:
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Brain",
            speech=f"{requested} is already the configured brain provider.",
            content=f"Active provider: {reasoning_provider.name}",
        )
    return AssistantResponse(
        face_state=FaceState.FOCUSED,
        caption="Brain restart required",
        speech=(
            f"I have not switched brains. Set BLOB_BRAIN_PROVIDER={requested} "
            "and restart Blob."
        ),
        content=(
            f"Current provider: {reasoning_provider.name}\n"
            f"Requested provider: {requested}\n"
            "Runtime hot-swap is intentionally disabled."
        ),
    )
