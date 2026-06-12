from __future__ import annotations

from server.reasoning.openai_provider import OpenAIResponsesProvider

from .runtime import AssistantRuntime


def build_runtime_from_environment() -> AssistantRuntime:
    reasoning_provider = OpenAIResponsesProvider.from_environment()
    if reasoning_provider is None:
        return AssistantRuntime()

    return AssistantRuntime(reasoning_provider=reasoning_provider)
