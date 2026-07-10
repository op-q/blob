from __future__ import annotations

import os
from typing import Any

from .repositories import AssistantSessionRecord, MemoryItemRecord, UserRecord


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

    def is_entitled(self, user_id: str) -> bool:
        """Whether this user may use Blob, per the DB's own rule.

        Delegates to the ``public.is_entitled(uid)`` Postgres function
        (migration 0015), the single source of truth for the role/trial/
        subscription permission logic. A user with no account_access row is not
        entitled (the function fails closed).
        """
        row = self.connection.execute(
            "SELECT public.is_entitled(%s) AS entitled",
            (user_id,),
        ).fetchone()
        return bool(row and row["entitled"])


class PostgresMemoryRepository:
    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def upsert(
        self,
        user_id: str,
        kind: str,
        content: str,
        confidence: float = 1.0,
        source: str = "user",
    ) -> MemoryItemRecord:
        try:
            row = self.connection.execute(
                """
                INSERT INTO public.memory_items
                    (user_id, kind, content, confidence, source)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (user_id, kind, content) DO UPDATE SET
                    confidence = greatest(public.memory_items.confidence, excluded.confidence),
                    source = excluded.source,
                    status = 'active',
                    updated_at = now()
                RETURNING id, user_id, kind, content, confidence, source, status
                """,
                (user_id, kind, content, confidence, source),
            ).fetchone()
        except Exception:
            self.connection.rollback()
            raise
        else:
            self.connection.commit()

        return postgres_memory_item_from_row(row)

    def list_for_user(
        self,
        user_id: str,
        *,
        status: str = "active",
    ) -> list[MemoryItemRecord]:
        rows = self.connection.execute(
            """
            SELECT id, user_id, kind, content, confidence, source, status
            FROM public.memory_items
            WHERE user_id = %s AND status = %s
            ORDER BY updated_at DESC, created_at DESC
            """,
            (user_id, status),
        ).fetchall()
        return [postgres_memory_item_from_row(row) for row in rows]

    def search_for_user(
        self,
        user_id: str,
        query: str,
        *,
        limit: int = 8,
    ) -> list[MemoryItemRecord]:
        pattern = f"%{query.strip()}%"
        rows = self.connection.execute(
            """
            SELECT id, user_id, kind, content, confidence, source, status
            FROM public.memory_items
            WHERE user_id = %s
              AND status = 'active'
              AND (content ILIKE %s OR kind ILIKE %s)
            ORDER BY updated_at DESC, created_at DESC
            LIMIT %s
            """,
            (user_id, pattern, pattern, limit),
        ).fetchall()
        return [postgres_memory_item_from_row(row) for row in rows]

    def forget_for_user(self, user_id: str, query: str) -> list[MemoryItemRecord]:
        normalized_query = query.strip()
        if not normalized_query:
            return []

        pattern = f"%{normalized_query}%"
        try:
            rows = self.connection.execute(
                """
                UPDATE public.memory_items
                SET status = 'archived',
                    updated_at = now()
                WHERE user_id = %s
                  AND status = 'active'
                  AND (
                    id::text = %s
                    OR id::text LIKE %s
                    OR content ILIKE %s
                    OR kind ILIKE %s
                  )
                RETURNING id, user_id, kind, content, confidence, source, status
                """,
                (
                    user_id,
                    normalized_query,
                    f"{normalized_query}%",
                    pattern,
                    pattern,
                ),
            ).fetchall()
        except Exception:
            self.connection.rollback()
            raise
        else:
            self.connection.commit()

        return [postgres_memory_item_from_row(row) for row in rows]

    def mark_used(self, memory_id: str) -> None:
        try:
            self.connection.execute(
                """
                UPDATE public.memory_items
                SET last_used_at = now(),
                    updated_at = now()
                WHERE id = %s
                """,
                (memory_id,),
            )
        except Exception:
            self.connection.rollback()
            raise
        else:
            self.connection.commit()


def postgres_memory_item_from_row(row: Any) -> MemoryItemRecord:
    return MemoryItemRecord(
        id=str(row["id"]),
        user_id=str(row["user_id"]),
        kind=str(row["kind"]),
        content=str(row["content"]),
        confidence=float(row["confidence"]),
        source=str(row["source"]),
        status=str(row["status"]),
    )
