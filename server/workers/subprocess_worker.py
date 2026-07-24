from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .config import WorkerPathError, WorkerPathPolicy
from .models import (
    WorkerAccessMode,
    WorkerAvailability,
    WorkerRequest,
    WorkerResult,
    WorkerStatus,
)


@dataclass(frozen=True)
class ProcessOutcome:
    exit_code: int
    stdout: str = ""
    stderr: str = ""


ProcessRunner = Callable[[Sequence[str], Path, int], ProcessOutcome]
ExecutableFinder = Callable[[str], str | None]


_SECRET_PATTERNS = (
    re.compile(
        r"(?i)(\b(?:api[_-]?key|access[_-]?token|auth[_-]?token|password|secret)\b\s*[:=]\s*)([^\s,;\"']+)"
    ),
    re.compile(r"(?i)(\bAuthorization\s*:\s*Bearer\s+)([^\s]+)"),
    re.compile(r"\b(?:sk|rk|xox[baprs]|gh[pousr])-[A-Za-z0-9_\-]{8,}\b"),
)


def run_process(
    command: Sequence[str],
    cwd: Path,
    timeout_seconds: int,
) -> ProcessOutcome:
    completed = subprocess.run(
        list(command),
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        shell=False,
        check=False,
        env=worker_subprocess_environment(),
    )
    return ProcessOutcome(
        exit_code=completed.returncode,
        stdout=completed.stdout or "",
        stderr=completed.stderr or "",
    )


class SubprocessWorker:
    name = "subprocess"
    description = "Generic bounded subprocess worker."

    def __init__(
        self,
        *,
        command: Sequence[str],
        path_policy: WorkerPathPolicy,
        output_limit: int,
        runner: ProcessRunner = run_process,
        executable_finder: ExecutableFinder = shutil.which,
        authentication_command: Sequence[str] | None = None,
    ) -> None:
        self.command = tuple(command)
        self.path_policy = path_policy
        self.output_limit = output_limit
        self.runner = runner
        self.executable_finder = executable_finder
        self.authentication_command = (
            tuple(authentication_command) if authentication_command else None
        )

    def availability(self) -> WorkerAvailability:
        if not self.command:
            return WorkerAvailability(
                worker=self.name,
                available=False,
                installed=False,
                authenticated=None,
                detail="command is not configured",
            )
        executable = self.command[0]
        installed = self.executable_finder(executable) is not None
        if not installed:
            return WorkerAvailability(
                worker=self.name,
                available=False,
                installed=False,
                authenticated=None,
                detail=f"executable not found: {executable}",
            )
        if self.authentication_command is None:
            return WorkerAvailability(
                worker=self.name,
                available=True,
                installed=True,
                authenticated=None,
                detail="installed; authentication is checked by the command when needed",
            )
        try:
            probe = self.runner(self.authentication_command, Path.cwd(), 10)
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            probe = ProcessOutcome(exit_code=1)
        authenticated = probe.exit_code == 0
        return WorkerAvailability(
            worker=self.name,
            available=authenticated,
            installed=True,
            authenticated=authenticated,
            detail=(
                "installed and authenticated"
                if authenticated
                else "installed but not authenticated"
            ),
        )

    def supports_mode(self, mode: WorkerAccessMode) -> bool:
        return mode in {WorkerAccessMode.INSPECT, WorkerAccessMode.EDIT}

    def unsupported_mode_detail(self, mode: WorkerAccessMode) -> str:
        if mode == WorkerAccessMode.EXECUTE:
            return (
                "execute mode is disabled for this worker until a narrow "
                "allowlisted workflow is configured"
            )
        return f"{self.name} does not support {mode.value} mode"

    def build_command(self, request: WorkerRequest, cwd: Path) -> tuple[str, ...]:
        raise NotImplementedError

    def command_display(
        self,
        request: WorkerRequest,
        cwd: Path,
    ) -> tuple[str, ...]:
        raise NotImplementedError

    def summary_from_output(self, stdout: str, stderr: str) -> str:
        for text in (stdout, stderr):
            compact = " ".join(text.strip().split())
            if compact:
                return truncate_text(compact, 2_000)
        return f"{self.name} finished without a textual summary."

    def run(self, request: WorkerRequest) -> WorkerResult:
        started_at = datetime.now(UTC)
        try:
            cwd = self.path_policy.resolve_working_directory(
                request.working_directory
            )
        except WorkerPathError as error:
            return self._result(
                request,
                WorkerStatus.BLOCKED,
                str(error),
                started_at,
                command_display=(),
            )

        if not self.supports_mode(request.access_mode):
            return self._result(
                request,
                WorkerStatus.BLOCKED,
                self.unsupported_mode_detail(request.access_mode),
                started_at,
                command_display=(),
            )

        escaped_links = escaping_symlinks(cwd)
        if escaped_links:
            return self._result(
                request,
                WorkerStatus.BLOCKED,
                "Worker directory contains symlinks that escape the approved "
                "directory: " + ", ".join(escaped_links[:10]),
                started_at,
                command_display=(),
            )

        availability = self.availability()
        if not availability.available:
            return self._result(
                request,
                WorkerStatus.UNAVAILABLE,
                f"{self.name} is unavailable: {availability.detail}",
                started_at,
                command_display=(),
            )

        git_root = git_repository_root(cwd)
        if request.access_mode == WorkerAccessMode.EDIT:
            if git_root is None:
                return self._result(
                    request,
                    WorkerStatus.BLOCKED,
                    "Edit mode requires a Git working tree.",
                    started_at,
                    command_display=(),
                )
            if git_root != cwd:
                return self._result(
                    request,
                    WorkerStatus.BLOCKED,
                    "Edit mode requires the approved working directory to be "
                    "the Git repository root.",
                    started_at,
                    command_display=(),
                )
            dirty = git_status(git_root)
            if dirty is None:
                return self._result(
                    request,
                    WorkerStatus.BLOCKED,
                    "Could not verify that the Git working tree is clean.",
                    started_at,
                    command_display=(),
                )
            if dirty:
                return self._result(
                    request,
                    WorkerStatus.BLOCKED,
                    "Edit mode requires a clean Git working tree.",
                    started_at,
                    command_display=(),
                )

        snapshot_root = git_root or cwd
        before = filesystem_snapshot(snapshot_root)
        head_before = git_head(git_root) if git_root is not None else None
        command = self.build_command(request, cwd)
        display = self.command_display(request, cwd)
        try:
            outcome = self.runner(command, cwd, request.timeout_seconds)
            status = (
                WorkerStatus.SUCCEEDED
                if outcome.exit_code == 0
                else WorkerStatus.FAILED
            )
            exit_code: int | None = outcome.exit_code
            stdout = redact_and_truncate(outcome.stdout, self.output_limit)
            stderr = redact_and_truncate(outcome.stderr, self.output_limit)
        except FileNotFoundError:
            status = WorkerStatus.UNAVAILABLE
            exit_code = 127
            stdout = ""
            stderr = f"executable not found: {self.command[0]}"
        except subprocess.TimeoutExpired as error:
            status = WorkerStatus.TIMED_OUT
            exit_code = None
            stdout = redact_and_truncate(timeout_text(error.stdout), self.output_limit)
            stderr = redact_and_truncate(timeout_text(error.stderr), self.output_limit)
            timeout_line = f"timed out after {request.timeout_seconds}s"
            stderr = f"{stderr}\n{timeout_line}".strip()
        except OSError as error:
            status = WorkerStatus.FAILED
            exit_code = None
            stdout = ""
            stderr = redact_and_truncate(str(error), self.output_limit)

        after = filesystem_snapshot(snapshot_root)
        changed = changed_files(before, after)
        head_after = git_head(git_root) if git_root is not None else None
        outside_cwd = [
            path
            for path in changed
            if not path_is_within((snapshot_root / path).resolve(strict=False), cwd)
        ]
        if request.access_mode == WorkerAccessMode.INSPECT and changed:
            status = WorkerStatus.FAILED
            stderr = append_detail(
                stderr,
                "inspect worker changed files despite read-only mode",
            )
        if outside_cwd:
            status = WorkerStatus.FAILED
            stderr = append_detail(
                stderr,
                "worker changed files outside the approved working directory",
            )
        if git_root is not None and head_after != head_before:
            status = WorkerStatus.FAILED
            stderr = append_detail(
                stderr,
                "worker changed Git HEAD; commits are not allowed",
            )

        summary = self.summary_from_output(stdout, stderr)
        if status == WorkerStatus.TIMED_OUT:
            summary = f"{self.name} timed out after {request.timeout_seconds}s."
        elif status == WorkerStatus.UNAVAILABLE:
            summary = f"{self.name} could not start: {stderr}"
        elif status != WorkerStatus.SUCCEEDED and not summary:
            summary = f"{self.name} failed."

        return WorkerResult(
            worker=self.name,
            status=status,
            summary=redact_and_truncate(summary, 2_000),
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            files_changed=tuple(changed),
            command_display=display,
            started_at=started_at,
            finished_at=datetime.now(UTC),
        )

    def _result(
        self,
        request: WorkerRequest,
        status: WorkerStatus,
        summary: str,
        started_at: datetime,
        *,
        command_display: tuple[str, ...],
    ) -> WorkerResult:
        return WorkerResult(
            worker=self.name,
            status=status,
            summary=redact_and_truncate(summary, 2_000),
            stdout="",
            stderr="",
            exit_code=None,
            files_changed=(),
            command_display=command_display,
            started_at=started_at,
            finished_at=datetime.now(UTC),
        )


def worker_prompt(request: WorkerRequest, cwd: Path) -> str:
    scope_line = (
        "Read and analyze only; do not intentionally modify any file."
        if request.access_mode == WorkerAccessMode.INSPECT
        else "Edits may only touch files inside the approved working directory."
    )
    lines = [
        "You are a bounded coding worker acting for Blob.",
        f"Approved working directory: {cwd}",
        f"Access mode: {request.access_mode.value}",
        scope_line,
        "Do not commit, push, merge, create branches, or change Git HEAD.",
        "Do not read credentials or unrelated files outside the approved directory.",
        "Return a concise, factual summary of what you inspected or changed.",
        "",
        "Task:",
        request.task.strip(),
    ]
    if request.context.strip():
        lines.extend(("", "Context:", request.context.strip()))
    return "\n".join(lines)


def redact_text(value: str) -> str:
    redacted = value
    for index, pattern in enumerate(_SECRET_PATTERNS):
        if index < 2:
            redacted = pattern.sub(r"\1[REDACTED]", redacted)
        else:
            redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def redact_and_truncate(value: str, limit: int) -> str:
    return truncate_text(redact_text(value or ""), limit)


def truncate_text(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    marker = f"\n...[truncated {len(value) - limit} characters]...\n"
    remaining = max(0, limit - len(marker))
    head = remaining // 2
    tail = remaining - head
    return value[:head] + marker + (value[-tail:] if tail else "")


def timeout_text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def append_detail(current: str, detail: str) -> str:
    return f"{current}\n{detail}".strip()


def filesystem_snapshot(root: Path) -> dict[str, tuple[int, int, int]]:
    snapshot: dict[str, tuple[int, int, int]] = {}
    for directory, directory_names, file_names in os.walk(
        root,
        topdown=True,
        followlinks=False,
    ):
        directory_path = Path(directory)
        for name in directory_names:
            path = directory_path / name
            try:
                stat = path.lstat()
            except OSError:
                continue
            relative = path.relative_to(root).as_posix() + "/"
            snapshot[relative] = (stat.st_mtime_ns, stat.st_size, stat.st_mode)
        directory_names[:] = [
            name
            for name in directory_names
            if name != ".git" and not (directory_path / name).is_symlink()
        ]
        for name in file_names:
            path = directory_path / name
            try:
                stat = path.lstat()
            except OSError:
                continue
            relative = path.relative_to(root).as_posix()
            snapshot[relative] = (stat.st_mtime_ns, stat.st_size, stat.st_mode)
    return snapshot


def changed_files(
    before: dict[str, tuple[int, int, int]],
    after: dict[str, tuple[int, int, int]],
) -> list[str]:
    return sorted(
        path
        for path in before.keys() | after.keys()
        if before.get(path) != after.get(path)
    )


def git_repository_root(cwd: Path) -> Path | None:
    outcome = metadata_process(("git", "rev-parse", "--show-toplevel"), cwd)
    if outcome.exit_code != 0 or not outcome.stdout.strip():
        return None
    path = Path(outcome.stdout.strip()).resolve(strict=False)
    return path if path.is_dir() else None


def git_status(root: Path) -> str | None:
    outcome = metadata_process(
        ("git", "status", "--porcelain", "--untracked-files=all"),
        root,
    )
    return outcome.stdout if outcome.exit_code == 0 else None


def git_head(root: Path | None) -> str | None:
    if root is None:
        return None
    outcome = metadata_process(("git", "rev-parse", "HEAD"), root)
    return outcome.stdout.strip() if outcome.exit_code == 0 else None


def metadata_process(command: Sequence[str], cwd: Path) -> ProcessOutcome:
    try:
        return run_process(command, cwd, 10)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return ProcessOutcome(exit_code=1)


def path_is_within(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def escaping_symlinks(root: Path) -> list[str]:
    escaped: list[str] = []
    for directory, directory_names, file_names in os.walk(
        root,
        topdown=True,
        followlinks=False,
    ):
        directory_path = Path(directory)
        names = [*directory_names, *file_names]
        for name in names:
            path = directory_path / name
            if not path.is_symlink():
                continue
            target = path.resolve(strict=False)
            if not path_is_within(target, root):
                escaped.append(path.relative_to(root).as_posix())
        directory_names[:] = [
            name for name in directory_names if not (directory_path / name).is_symlink()
        ]
    return sorted(escaped)


def worker_subprocess_environment() -> dict[str, str]:
    """Return the normal CLI environment without unrelated secret variables."""
    secret_markers = (
        "API_KEY",
        "AUTH_TOKEN",
        "ACCESS_TOKEN",
        "PASSWORD",
        "SECRET",
        "CREDENTIAL",
        "DATABASE_URL",
        "DSN",
        "PROXY",
    )
    excluded_names = {
        "GIT_ASKPASS",
        "SSH_ASKPASS",
        "SSH_AUTH_SOCK",
    }
    return {
        name: value
        for name, value in os.environ.items()
        if name not in excluded_names
        and not any(marker in name.upper() for marker in secret_markers)
    }


def json_result_text(stdout: str, *, keys: Sequence[str]) -> str:
    try:
        payload = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        return ""
    if not isinstance(payload, dict):
        return ""
    for key in keys:
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""
