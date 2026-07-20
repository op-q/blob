from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import shlex
import sqlite3
import sys
from collections.abc import Mapping

from server.deployment import (
    DeploymentConfigurationError,
    operating_mode_from_environment,
    self_hosted_token_is_valid,
)
from server.storage.database import default_database_path
from server.workers.config import unsafe_root_reason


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
OPTIONAL_REASONING_KEYS = (
    "OLLAMA_MODEL",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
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
        operating_mode_check(environment),
        self_hosted_access_check(environment),
        SetupCheck(
            "local core keys",
            "ok",
            "none required for SQLite memory, notes, and offline reasoning",
        ),
        python_check(),
        sqlite_check(db_path),
        migrations_check(migrations_path),
        reasoning_check(environment),
        workers_check(environment),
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
    required = {
        "users",
        "connector_definitions",
        "assistant_sessions",
        "memory_items",
        "worker_definitions",
        "worker_jobs",
    }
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
    selected = env.get("BLOB_BRAIN_PROVIDER", "").strip().lower()
    requirements = {
        "ollama": "OLLAMA_MODEL",
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
    }
    if selected == "offline":
        return SetupCheck("reasoning", "ok", "offline provider explicitly selected")
    if selected in requirements:
        required = requirements[selected]
        if is_set(env, required):
            return SetupCheck("reasoning", "ok", f"{selected} explicitly selected")
        return SetupCheck(
            "reasoning",
            "missing",
            f"BLOB_BRAIN_PROVIDER={selected} requires {required}; no fallback will be used",
        )
    if selected:
        return SetupCheck(
            "reasoning",
            "missing",
            "BLOB_BRAIN_PROVIDER must be offline, ollama, openai, or anthropic",
        )
    if is_set(env, "OLLAMA_MODEL"):
        return SetupCheck("reasoning", "ok", "Ollama configured")
    if is_set(env, "OPENAI_API_KEY"):
        return SetupCheck("reasoning", "ok", "OpenAI hosted reasoning configured")
    if is_set(env, "ANTHROPIC_API_KEY"):
        return SetupCheck("reasoning", "ok", "Anthropic hosted reasoning configured")
    return SetupCheck(
        "reasoning",
        "optional",
        "offline provider active; set a provider selector and its required configuration",
    )


def operating_mode_check(env: Mapping[str, str]) -> SetupCheck:
    try:
        mode = operating_mode_from_environment(env)
    except DeploymentConfigurationError as error:
        return SetupCheck(
            "operating mode",
            "missing",
            str(error),
        )
    details = {
        "local": "computer-local SQLite path; hosted auth and billing dormant",
        "hosted": "mobile-cloud Supabase/auth/entitlement path",
        "self_hosted": "owner-server SQLite path with bearer authentication",
    }
    detail = details[mode]
    return SetupCheck("operating mode", "ok", f"{mode}; {detail}")


def self_hosted_access_check(env: Mapping[str, str]) -> SetupCheck:
    try:
        mode = operating_mode_from_environment(env)
    except DeploymentConfigurationError:
        return SetupCheck(
            "self-hosted access",
            "optional",
            "mode is invalid; fix BLOB_MODE first",
        )
    if mode != "self_hosted":
        return SetupCheck(
            "self-hosted access",
            "optional",
            f"not used in {mode} mode",
        )
    if not self_hosted_token_is_valid(env):
        return SetupCheck(
            "self-hosted access",
            "missing",
            "BLOB_SELF_HOSTED_TOKEN must contain at least 32 characters",
        )
    host = env.get("ASSISTANT_API_HOST", "127.0.0.1").strip() or "127.0.0.1"
    exposure = (
        "loopback only"
        if host in {"127.0.0.1", "localhost", "::1"}
        else "non-loopback; use TLS reverse proxy and strict allowed origins"
    )
    return SetupCheck(
        "self-hosted access",
        "ok",
        f"owner token configured; {exposure}",
    )


def workers_check(env: Mapping[str, str]) -> SetupCheck:
    raw_roots = env.get("BLOB_ALLOWED_ROOTS", "").strip()
    if not raw_roots:
        roots_detail = "no approved roots; worker execution fails closed"
        root_status = "optional"
    else:
        rejected: list[str] = []
        approved: list[str] = []
        for raw in raw_roots.replace("\n", ",").split(","):
            raw = raw.strip()
            if not raw:
                continue
            path = Path(raw).expanduser()
            if not path.is_absolute():
                rejected.append(raw)
                continue
            resolved = path.resolve(strict=False)
            if unsafe_root_reason(resolved) is not None:
                rejected.append(str(resolved))
            else:
                approved.append(str(resolved))
        if rejected:
            return SetupCheck(
                "local workers",
                "missing",
                "rejected root(s): " + ", ".join(rejected),
            )
        roots_detail = "approved roots: " + ", ".join(approved)
        root_status = "ok"

    executable_lines: list[str] = []
    for name, variable, default in (
        ("codex", "BLOB_CODEX_COMMAND", "codex"),
        ("claude", "BLOB_CLAUDE_COMMAND", "claude"),
    ):
        raw_command = env.get(variable, default).strip() or default
        try:
            executable = shlex.split(raw_command)[0]
        except (ValueError, IndexError):
            executable_lines.append(f"{name}=invalid command")
            continue
        state = "installed" if shutil.which(executable) else "not installed"
        executable_lines.append(f"{name}={state}")
    return SetupCheck(
        "local workers",
        root_status,
        roots_detail + "; " + ", ".join(executable_lines),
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
    missing = missing_keys(env, ("SUPABASE_URL", "DATABASE_URL"))
    if not (
        is_set(env, "SUPABASE_PUBLISHABLE_KEY")
        or is_set(env, "SUPABASE_ANON_KEY")
    ):
        missing.insert(1, "SUPABASE_PUBLISHABLE_KEY (or SUPABASE_ANON_KEY)")
    if not missing:
        return SetupCheck("supabase auth", "ok", "email OTP auth can run")

    try:
        mode = operating_mode_from_environment(env)
    except DeploymentConfigurationError:
        mode = "invalid"
    status = "missing" if mode == "hosted" else "optional"
    suffix = (
        "hosted HTTP/WebSocket routes fail closed"
        if mode == "hosted"
        else "not required for local or self-hosted operation"
    )
    return SetupCheck(
        "supabase auth",
        status,
        f"missing {', '.join(missing)}; {suffix}",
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
        "The local deployment profile is intentionally zero-key by default.",
        "",
    ]
    lines.extend(check.line() for check in checks)
    return "\n".join(lines)


def main() -> None:
    print(format_report(build_setup_report()))


if __name__ == "__main__":
    main()
