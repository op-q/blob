from __future__ import annotations

import os
from typing import Any

from .repositories import AssistantSessionRecord, UserRecord


class PostgresConfigurationError(RuntimeError):
    pass


def connect_postgres(database_url: str | None = None) -> Any:
    url = database_url or os.environ.get("DATABASE_URL")
    if not url:
        raise PostgresConfigurationError("DATABASE_URL is required.")

    try:
        import psycopg
        from psycopg.rows import dict_row
    except ModuleNotFoundError as error:
        raise PostgresConfigurationError(
            "psycopg is required for Supabase Postgres access. "
            "Run `python3 -m pip install -e .`."
        ) from error

    return psycopg.connect(url, row_factory=dict_row)


class PostgresAssistantRepository:
    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def upsert_profile(self, user: UserRecord) -> None:
        try:
            self.connection.execute(
                """
                INSERT INTO public.profiles (id, display_name, email)
                VALUES (%s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    display_name = excluded.display_name,
                    email = excluded.email,
                    updated_at = now()
                """,
                (user.id, user.display_name, user.email),
            )
        except Exception:
            self.connection.rollback()
            raise
        else:
            self.connection.commit()

    def create_assistant_session(
        self,
        user_id: str,
        client_kind: str = "terminal",
    ) -> AssistantSessionRecord:
        try:
            row = self.connection.execute(
                """
                INSERT INTO public.assistant_sessions (user_id, client_kind)
                VALUES (%s, %s)
                RETURNING id, user_id, client_kind, status
                """,
                (user_id, client_kind),
            ).fetchone()
        except Exception:
            self.connection.rollback()
            raise
        else:
            self.connection.commit()

        return AssistantSessionRecord(
            id=str(row["id"]),
            user_id=str(row["user_id"]),
            client_kind=str(row["client_kind"]),
            status=str(row["status"]),
        )
