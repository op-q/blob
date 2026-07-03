from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path


class ProtectedPathError(PermissionError):
    pass


class ProtectedOperationError(PermissionError):
    pass


EXACT_PROTECTED_PATHS = {
    "AGENTS.md",
    "Dockerfile",
    "docs/product/autopilot.md",
    "fly.toml",
}

PROTECTED_PREFIXES = (
    ".github/",
    "server/auth/",
    "server/billing/",
)

PROTECTED_NAME_MARKERS = (
    "secret",
    "secrets",
)

DESTRUCTIVE_GIT_PATTERNS = (
    ("push", "--force"),
    ("push", "-f"),
    ("reset", "--hard"),
    ("branch", "-D"),
    ("branch", "--delete", "--force"),
    ("checkout", "main"),
    ("switch", "main"),
    ("rebase",),
)


def is_protected_path(path: str | Path) -> bool:
    normalized = normalize_repo_path(path)
    if not normalized:
        return False
    if normalized in EXACT_PROTECTED_PATHS:
        return True
    if normalized.startswith(".env"):
        return True
    if any(normalized.startswith(prefix) for prefix in PROTECTED_PREFIXES):
        return True
    if any(marker in normalized.lower() for marker in PROTECTED_NAME_MARKERS):
        return True
    if normalized.startswith("supabase/migrations/"):
        return Path(normalized).exists()
    return False


def assert_write_allowed(paths: Iterable[str | Path]) -> None:
    blocked = [normalize_repo_path(path) for path in paths if is_protected_path(path)]
    if blocked:
        raise ProtectedPathError(
            "Autopilot may not write protected path(s): " + ", ".join(blocked)
        )


def assert_git_operation_allowed(command: Sequence[str]) -> None:
    normalized = tuple(part.strip() for part in command if part.strip())
    if not normalized:
        return
    if normalized[0] == "git":
        normalized = normalized[1:]
    for pattern in DESTRUCTIVE_GIT_PATTERNS:
        if all(part in normalized for part in pattern):
            raise ProtectedOperationError(
                "Autopilot may not run protected git operation: "
                + " ".join(command)
            )


def normalize_repo_path(path: str | Path) -> str:
    raw = str(path).strip()
    if not raw:
        return ""
    normalized = raw.replace("\\", "/")
    if normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized.strip("/")
