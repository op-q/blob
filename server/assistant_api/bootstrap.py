from __future__ import annotations

import os

from server.auth.services import EmailOtpAuthService
from server.auth.supabase import SupabaseAuthClient, SupabaseTerminalAuthService
from server.reasoning.ollama_provider import OllamaReasoningProvider
from server.reasoning.openai_provider import OpenAIResponsesProvider
from server.storage.postgres import PostgresAssistantRepository, connect_postgres

from .runtime import AssistantRuntime


def build_runtime_from_environment() -> AssistantRuntime:
    reasoning_provider = (
        OllamaReasoningProvider.from_environment()
        or OpenAIResponsesProvider.from_environment()
    )
    if reasoning_provider is None:
        return AssistantRuntime()

    return AssistantRuntime(reasoning_provider=reasoning_provider)


def build_auth_service_from_environment() -> EmailOtpAuthService | None:
    supabase_url = os.environ.get("SUPABASE_URL")
    supabase_publishable_key = (
        os.environ.get("SUPABASE_PUBLISHABLE_KEY")
        or os.environ.get("SUPABASE_ANON_KEY")
    )
    database_url = os.environ.get("DATABASE_URL")

    if not supabase_url or not supabase_publishable_key or not database_url:
        return None

    auth_client = SupabaseAuthClient(supabase_url, supabase_publishable_key)
    repository = PostgresAssistantRepository(connect_postgres(database_url))
    return SupabaseTerminalAuthService(auth_client, repository)
