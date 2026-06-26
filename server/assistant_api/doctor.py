from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import sqlite3
import sys
from collections.abc import Mapping

from server.storage.database import default_database_path


LOCAL_SERVER_KEYS: tuple[str, ...] = ()
SUPABASE_PUSH_KEYS = (
    "SUPABASE_PROJECT_REF",
    "SUPABASE_ACCESS_TOKEN",
    "SUPABASE_DB_PASSWORD",
    "DATABASE_URL",
)
SUPABASE_LINK_KEYS = (
    "SUPABASE_PROJECT_REF",
    "SUPABASE_DB_PASSWORD",
)
SUPABASE_AUTH_KEYS = (
    "SUPABASE_URL",
    "SUPABASE_PUBLISHABLE_KEY",
    "DATABASE_URL",
)
OPTIONAL_REASONING_KEYS = (
    "OLLAMA_MODEL",
    "OPENAI_API_KEY",
)
OPTIONAL_CONNECTOR_KEYS = (
    "BRAVE_SEARCH_API_KEY",
)


@dataclass(frozen=True)
class SetupCheck:
    label: str
    status: str
    detail: str

    def line(self) -> str:
        return f"[{self.status}] {self.label}: {self.detail}"


def build_setup_report(
    env: Mapping[str, str] | None = None,
    *,
    supabase_cli: str | None = None,
    database_path: Path | None = None,
    migrations_path: Path = Path("supabase/migrations"),
) -> list[SetupCheck]:
    environment = env if env is not None else os.environ
    db_path = database_path or default_database_path()
    cli_path = (
        supabase_cli
        if supabase_cli is not None
        else shutil.which("supabase") or shutil.which("npx")
    )

    checks = [
        SetupCheck(
            "local server keys",
            "ok",
            "none required for terminal/API, SQLite memory, and notes",
        ),
        python_check(),
        sqlite_check(db_path),
        migrations_check(migrations_path),
        reasoning_check(environment),
        connector_key_check(environment),
        supabase_auth_check(environment),
        supabase_push_check(environment, cli_path),
    ]
    return checks


def python_check() -> SetupCheck:
    version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if sys.version_info >= (3, 12):
        return SetupCheck("python", "ok", f"{version}")
    return SetupCheck("python", "missing", f"{version}; Python 3.12+ is expected")


def sqlite_check(path: Path) -> SetupCheck:
    if not path.exists():
        return SetupCheck(
            "local sqlite",
            "missing",
            f"{path}; run python3 -m server.storage",
        )

    tables = sqlite_tables(path)
    required = {"users", "connector_definitions", "assistant_sessions", "memory_items"}
    missing_tables = sorted(required - tables)
    if missing_tables:
        return SetupCheck(
            "local sqlite",
            "missing",
            f"{path}; missing tables: {', '.join(missing_tables)}",
        )

    return SetupCheck("local sqlite", "ok", str(path))


def migrations_check(path: Path) -> SetupCheck:
    if not path.exists():
        return SetupCheck("supabase migrations", "missing", f"{path} not found")

    migrations = sorted(path.glob("*.sql"))
    if not migrations:
        return SetupCheck("supabase migrations", "missing", "no SQL migrations found")

    return SetupCheck(
        "supabase migrations",
        "ok",
        ", ".join(migration.name for migration in migrations),
    )


def reasoning_check(env: Mapping[str, str]) -> SetupCheck:
    if is_set(env, "OLLAMA_MODEL"):
        return SetupCheck("reasoning", "ok", "Ollama configured")
    if is_set(env, "OPENAI_API_KEY"):
        return SetupCheck("reasoning", "ok", "OpenAI hosted reasoning configured")
    return SetupCheck(
        "reasoning",
        "optional",
        "offline provider active; set OLLAMA_MODEL or OPENAI_API_KEY for a real model",
    )


def connector_key_check(env: Mapping[str, str]) -> SetupCheck:
    if is_set(env, "BRAVE_SEARCH_API_KEY"):
        return SetupCheck("web_search connector", "ok", "Brave Search key configured")
    return SetupCheck(
        "web_search connector",
        "optional",
        "BRAVE_SEARCH_API_KEY only needed for live web search",
    )


def supabase_auth_check(env: Mapping[str, str]) -> SetupCheck:
    missing = missing_keys(env, SUPABASE_AUTH_KEYS)
    if not missing:
        return SetupCheck("supabase auth", "ok", "email OTP auth can run")

    return SetupCheck(
        "supabase auth",
        "optional",
        f"missing {', '.join(missing)}; local terminal still works",
    )


def supabase_push_check(
    env: Mapping[str, str],
    cli_path: str | None,
) -> SetupCheck:
    missing_bits = []
    if cli_path is None:
        missing_bits.append("supabase CLI or npx")

    database_url_ready = is_set(env, "DATABASE_URL")
    linked_cli_ready = not missing_keys(env, SUPABASE_LINK_KEYS)
    token_ready = is_set(env, "SUPABASE_ACCESS_TOKEN")

    if cli_path is not None and database_url_ready:
        return SetupCheck(
            "supabase db push",
            "ok",
            "CLI available; DATABASE_URL can push with --db-url",
        )

    if cli_path is not None and linked_cli_ready:
        auth_detail = (
            "SUPABASE_ACCESS_TOKEN present"
            if token_ready
            else "run supabase login or set SUPABASE_ACCESS_TOKEN"
        )
        return SetupCheck(
            "supabase db push",
            "ok",
            f"CLI available; linked-project vars present; {auth_detail}",
        )

    missing_direct = [] if database_url_ready else ["DATABASE_URL"]
    missing_linked = missing_keys(env, SUPABASE_LINK_KEYS)
    if missing_direct or missing_linked:
        alternatives: list[str] = []
        if missing_direct:
            alternatives.append(", ".join(missing_direct))
        if missing_linked:
            alternatives.append("linked vars " + ", ".join(missing_linked))
        missing_bits.append("either " + " or ".join(alternatives))

    if missing_bits:
        return SetupCheck(
            "supabase db push",
            "missing",
            "missing " + ", ".join(missing_bits),
        )

    return SetupCheck("supabase db push", "ok", "CLI and required env vars are present")


def sqlite_tables(path: Path) -> set[str]:
    uri = f"file:{path}?mode=ro"
    try:
        connection = sqlite3.connect(uri, uri=True)
    except sqlite3.Error:
        return set()

    try:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    finally:
        connection.close()

    return {str(row[0]) for row in rows}


def is_set(env: Mapping[str, str], key: str) -> bool:
    value = env.get(key, "").strip()
    if not value:
        return False

    lowered = value.lower()
    placeholder_markers = (
        "[project-ref]",
        "[password]",
        "your-project-ref",
        "your-password",
        "your-token",
        "your-key",
    )
    return not any(marker in lowered for marker in placeholder_markers)


def missing_keys(env: Mapping[str, str], keys: tuple[str, ...]) -> list[str]:
    return [key for key in keys if not is_set(env, key)]


def format_report(checks: list[SetupCheck]) -> str:
    lines = [
        "Blob server doctor",
        "Local server path is intentionally zero-key by default.",
        "",
    ]
    lines.extend(check.line() for check in checks)
    return "\n".join(lines)


def main() -> None:
    print(format_report(build_setup_report()))


if __name__ == "__main__":
    main()
