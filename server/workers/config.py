from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass
from pathlib import Path

from server.deployment import operating_mode_from_environment

from .models import WorkerAccessMode


DEFAULT_WORKER_TIMEOUT_SECONDS = 1800
DEFAULT_WORKER_OUTPUT_LIMIT = 50_000
DEFAULT_CLAUDE_MAX_TURNS = 12
_UNSAFE_ROOTS = frozenset(
    {
        Path("/"),
        Path("/bin"),
        Path("/boot"),
        Path("/dev"),
        Path("/etc"),
        Path("/home"),
        Path("/opt"),
        Path("/proc"),
        Path("/root"),
        Path("/run"),
        Path("/sbin"),
        Path("/srv"),
        Path("/sys"),
        Path("/tmp"),
        Path("/usr"),
        Path("/var"),
        Path("/media"),
        Path("/mnt"),
    }
)
_SENSITIVE_HOME_PATHS = (
    ".ssh",
    ".config",
    ".local/share",
    ".aws",
    ".azure",
    ".docker",
    ".gnupg",
    ".kube",
    ".npmrc",
    ".pypirc",
)


class WorkerConfigurationError(ValueError):
    pass


class WorkerPathError(PermissionError):
    pass


@dataclass(frozen=True)
class WorkerConfig:
    blob_mode: str
    allowed_roots: tuple[Path, ...]
    allowed_root_errors: tuple[str, ...]
    default_worker: str
    default_access_mode: WorkerAccessMode
    require_approval_for_writes: bool
    require_approval_for_execution: bool
    timeout_seconds: int
    output_limit: int
    codex_command: tuple[str, ...]
    claude_command: tuple[str, ...]
    ollama_worker_command: tuple[str, ...]
    ollama_worker_model: str
    claude_max_turns: int

    @classmethod
    def from_environment(cls) -> "WorkerConfig":
        blob_mode = operating_mode_from_environment()
        roots, root_errors = allowed_roots_from_environment()
        default_mode = worker_access_mode_from_environment(
            os.environ.get("BLOB_DEFAULT_WORKER_MODE", "inspect")
        )
        return cls(
            blob_mode=blob_mode,
            allowed_roots=roots,
            allowed_root_errors=root_errors,
            default_worker=(
                os.environ.get("BLOB_DEFAULT_WORKER", "codex").strip().lower()
                or "codex"
            ),
            default_access_mode=default_mode,
            require_approval_for_writes=env_bool(
                "BLOB_REQUIRE_APPROVAL_FOR_WRITES",
                True,
            ),
            require_approval_for_execution=env_bool(
                "BLOB_REQUIRE_APPROVAL_FOR_EXECUTION",
                True,
            ),
            timeout_seconds=env_positive_int(
                "BLOB_WORKER_TIMEOUT_SECONDS",
                DEFAULT_WORKER_TIMEOUT_SECONDS,
            ),
            output_limit=env_positive_int(
                "BLOB_WORKER_OUTPUT_LIMIT",
                DEFAULT_WORKER_OUTPUT_LIMIT,
            ),
            codex_command=command_from_environment("BLOB_CODEX_COMMAND", "codex"),
            claude_command=command_from_environment("BLOB_CLAUDE_COMMAND", "claude"),
            ollama_worker_command=command_from_environment(
                "BLOB_OLLAMA_WORKER_COMMAND",
                "",
            ),
            ollama_worker_model=os.environ.get(
                "BLOB_OLLAMA_WORKER_MODEL",
                "",
            ).strip(),
            claude_max_turns=env_positive_int(
                "BLOB_CLAUDE_MAX_TURNS",
                DEFAULT_CLAUDE_MAX_TURNS,
            ),
        )


@dataclass(frozen=True)
class WorkerPathPolicy:
    allowed_roots: tuple[Path, ...]

    def resolve_working_directory(self, value: str | Path) -> Path:
        raw = Path(value).expanduser()
        if not raw.is_absolute():
            raise WorkerPathError("Worker paths must be absolute.")
        try:
            resolved = raw.resolve(strict=True)
        except FileNotFoundError as error:
            raise WorkerPathError(f"Worker path does not exist: {raw}") from error
        if not resolved.is_dir():
            raise WorkerPathError(f"Worker path is not a directory: {resolved}")
        if unsafe_root_reason(resolved) is not None:
            raise WorkerPathError(
                f"Worker path is sensitive and cannot be approved: {resolved}"
            )
        if self.allowed_root_for(resolved) is None:
            raise WorkerPathError(
                f"Worker path is outside BLOB_ALLOWED_ROOTS: {resolved}"
            )
        return resolved

    def allowed_root_for(self, path: Path) -> Path | None:
        for root in self.allowed_roots:
            if path == root or root in path.parents:
                return root
        return None


def allowed_roots_from_environment() -> tuple[tuple[Path, ...], tuple[str, ...]]:
    raw = os.environ.get("BLOB_ALLOWED_ROOTS", "").strip()
    if not raw:
        return (), ()

    roots: list[Path] = []
    errors: list[str] = []
    for value in re.split(r"[,\n]", raw):
        value = value.strip()
        if not value:
            continue
        path = Path(value).expanduser()
        if not path.is_absolute():
            errors.append(f"not absolute: {value}")
            continue
        resolved = path.resolve(strict=False)
        reason = unsafe_root_reason(resolved)
        if reason is not None:
            errors.append(f"{resolved}: {reason}")
            continue
        if resolved not in roots:
            roots.append(resolved)
    return tuple(roots), tuple(errors)


def unsafe_root_reason(path: Path) -> str | None:
    resolved = path.resolve(strict=False)
    home = Path.home().resolve(strict=False)
    if resolved in _UNSAFE_ROOTS:
        return "broad system roots are not allowed"
    if resolved == home:
        return "the whole home directory is not allowed"
    for relative in _SENSITIVE_HOME_PATHS:
        sensitive = (home / relative).resolve(strict=False)
        if (
            resolved == sensitive
            or sensitive in resolved.parents
            or resolved in sensitive.parents
        ):
            return "credential and user-configuration directories are not allowed"
    return None


def worker_access_mode_from_environment(value: str) -> WorkerAccessMode:
    try:
        return WorkerAccessMode(value.strip().lower())
    except ValueError:
        return WorkerAccessMode.INSPECT


def command_from_environment(name: str, default: str) -> tuple[str, ...]:
    raw = os.environ.get(name, default).strip()
    if not raw:
        return ()
    try:
        return tuple(shlex.split(raw))
    except ValueError as error:
        raise WorkerConfigurationError(f"{name} is not a valid command.") from error


def env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_positive_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    if value is None:
        return default
    try:
        parsed = int(value)
    except ValueError:
        return default
    return parsed if parsed > 0 else default
