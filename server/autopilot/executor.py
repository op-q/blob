from __future__ import annotations

import os
import shlex
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from server.autopilot.guardrails import (
    ProtectedOperationError,
    assert_git_operation_allowed,
    is_protected_path,
    normalize_repo_path,
)
from server.autopilot.reviewer import (
    AutopilotReview,
    AutopilotReviewer,
    UNREADABLE_REVIEWER_VERDICT,
)

DEFAULT_ALLOWED_BRANCH = "dev"
DEFAULT_DELEGATE_COMMAND = ("codex", "exec", "--sandbox", "workspace-write")
DEFAULT_DELEGATE_TIMEOUT_SECONDS = 1800.0
DEFAULT_CHECK_TIMEOUT_SECONDS = 1200.0
REVIEW_MODE_OFF = "off"
REVIEW_MODE_REQUIRED = "required"
REVIEW_RESULT_DISABLED = "review disabled by owner setting"
REVIEW_RESULT_APPROVED = "review approved"


@dataclass(frozen=True)
class CommandResult:
    exit_code: int
    stdout: str = ""
    stderr: str = ""

    @property
    def ok(self) -> bool:
        return self.exit_code == 0

    def tail(self, limit: int = 400) -> str:
        combined = (self.stdout + "\n" + self.stderr).strip()
        if len(combined) <= limit:
            return combined
        return combined[-limit:]


@dataclass(frozen=True)
class CycleResult:
    status: str
    task: str = ""
    reason: str = ""
    files_changed: list[str] = field(default_factory=list)
    checks_run: str = ""
    review_result: str = ""
    commit_hash: str = ""
    detail: str = ""
    next_planned_task: str = ""

    @property
    def committed(self) -> bool:
        return self.status == "committed"


def run_subprocess(
    command: Sequence[str],
    *,
    cwd: Path,
    timeout: float,
) -> CommandResult:
    try:
        completed = subprocess.run(
            list(command),
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError as error:
        return CommandResult(exit_code=127, stderr=str(error))
    except subprocess.TimeoutExpired:
        return CommandResult(
            exit_code=124,
            stderr=f"timed out after {timeout:.0f}s: {' '.join(command)}",
        )
    return CommandResult(
        exit_code=completed.returncode,
        stdout=completed.stdout or "",
        stderr=completed.stderr or "",
    )


def delegate_command_from_env() -> tuple[str, ...]:
    raw = os.environ.get("BLOB_AUTOPILOT_CODEX_CMD", "").strip()
    if raw:
        return tuple(shlex.split(raw))
    return DEFAULT_DELEGATE_COMMAND


def default_check_command(repo_root: Path) -> tuple[str, ...]:
    raw = os.environ.get("BLOB_AUTOPILOT_CHECK_CMD", "").strip()
    if raw:
        return tuple(shlex.split(raw))
    venv_python = repo_root / ".venv" / "bin" / "python"
    python = str(venv_python) if venv_python.exists() else "python3"
    return (python, "-m", "unittest", "discover", "-s", "tests")


def review_mode_from_env() -> str:
    return normalize_review_mode(os.environ.get("BLOB_AUTOPILOT_REVIEW", ""))


def normalize_review_mode(value: str) -> str:
    if value.strip().lower() == REVIEW_MODE_OFF:
        return REVIEW_MODE_OFF
    return REVIEW_MODE_REQUIRED


class AutopilotExecutor:
    def __init__(
        self,
        repo_root: str | Path,
        *,
        run_command: Callable[..., CommandResult] = run_subprocess,
        delegate_command: Sequence[str] | None = None,
        check_command: Sequence[str] | None = None,
        reviewer: AutopilotReviewer | None = None,
        review_mode: str | None = None,
        allowed_branch: str = DEFAULT_ALLOWED_BRANCH,
        delegate_timeout: float = DEFAULT_DELEGATE_TIMEOUT_SECONDS,
        check_timeout: float = DEFAULT_CHECK_TIMEOUT_SECONDS,
    ) -> None:
        self.repo_root = Path(repo_root)
        self.run_command = run_command
        self.delegate_command = tuple(delegate_command or delegate_command_from_env())
        self.check_command = tuple(check_command or default_check_command(self.repo_root))
        self.reviewer = reviewer
        self.review_mode = (
            review_mode_from_env()
            if review_mode is None
            else normalize_review_mode(review_mode)
        )
        self.allowed_branch = allowed_branch
        self.delegate_timeout = delegate_timeout
        self.check_timeout = check_timeout

    def run_cycle(
        self,
        *,
        task: str,
        reason: str,
        packet: str,
        next_planned_task: str = "",
    ) -> CycleResult:
        if self.review_mode == REVIEW_MODE_REQUIRED and self.reviewer is None:
            return CycleResult(
                status="blocked",
                task=task,
                reason=reason,
                detail=(
                    "refusing to run: reviewer is required but no reviewer "
                    "provider is configured"
                ),
                next_planned_task=next_planned_task,
            )
        branch = self._current_branch()
        if branch != self.allowed_branch:
            return CycleResult(
                status="blocked",
                task=task,
                reason=reason,
                detail=(
                    f"refusing to run: current branch is '{branch}', autopilot "
                    f"commits are limited to '{self.allowed_branch}'"
                ),
                next_planned_task=next_planned_task,
            )
        if self._changed_paths():
            return CycleResult(
                status="blocked",
                task=task,
                reason=reason,
                detail=(
                    "refusing to run: working tree is not clean; autopilot will "
                    "not mix its changes with existing edits"
                ),
                next_planned_task=next_planned_task,
            )

        delegate = self.run_command(
            (*self.delegate_command, packet),
            cwd=self.repo_root,
            timeout=self.delegate_timeout,
        )
        if not delegate.ok:
            self._revert_working_tree()
            return CycleResult(
                status="failed",
                task=task,
                reason=reason,
                detail=(
                    "delegate command failed "
                    f"(exit {delegate.exit_code}): {delegate.tail()}"
                ),
                next_planned_task=next_planned_task,
            )

        changed = self._changed_paths()
        if not changed:
            return CycleResult(
                status="no-changes",
                task=task,
                reason=reason,
                detail="delegate finished without changing any files",
                next_planned_task=next_planned_task,
            )

        blocked = [
            path
            for path, status in changed
            if self._is_protected_change(path, status)
        ]
        if blocked:
            self._revert_working_tree()
            return CycleResult(
                status="blocked",
                task=task,
                reason=reason,
                files_changed=[path for path, _ in changed],
                detail=(
                    "delegate touched protected path(s), all changes reverted: "
                    + ", ".join(sorted(blocked))
                ),
                next_planned_task=next_planned_task,
            )

        checks = self.run_command(
            self.check_command,
            cwd=self.repo_root,
            timeout=self.check_timeout,
        )
        checks_label = " ".join(self.check_command)
        if not checks.ok:
            self._revert_working_tree()
            return CycleResult(
                status="failed",
                task=task,
                reason=reason,
                files_changed=[path for path, _ in changed],
                checks_run=f"{checks_label}: failed (exit {checks.exit_code})",
                detail=(
                    "validation failed, all changes reverted: " + checks.tail()
                ),
                next_planned_task=next_planned_task,
            )
        checks_run = f"{checks_label}: passed"

        add = self._git("add", "-A")
        if not add.ok:
            self._revert_working_tree()
            return CycleResult(
                status="failed",
                task=task,
                reason=reason,
                files_changed=[path for path, _ in changed],
                checks_run=checks_run,
                detail="staging failed, all changes reverted: " + add.tail(),
                next_planned_task=next_planned_task,
            )

        review_result = REVIEW_RESULT_DISABLED
        if self.review_mode == REVIEW_MODE_REQUIRED:
            staged_diff = self._git("diff", "--cached")
            if not staged_diff.ok:
                self._revert_working_tree()
                return CycleResult(
                    status="failed",
                    task=task,
                    reason=reason,
                    files_changed=[path for path, _ in changed],
                    checks_run=checks_run,
                    detail=(
                        "staged diff capture failed, all changes reverted: "
                        + staged_diff.tail()
                    ),
                    next_planned_task=next_planned_task,
                )
            try:
                review = self.reviewer.review(
                    task=task,
                    packet=packet,
                    staged_diff=staged_diff.stdout,
                )
                if not isinstance(review, AutopilotReview):
                    raise TypeError("reviewer returned an invalid verdict")
            except Exception:
                review = AutopilotReview.reject(UNREADABLE_REVIEWER_VERDICT)
            if not review.approved:
                reasons = "; ".join(review.reasons)
                review_result = f"review rejected: {reasons}"
                self._revert_working_tree()
                return CycleResult(
                    status="failed",
                    task=task,
                    reason=reason,
                    files_changed=[path for path, _ in changed],
                    checks_run=checks_run,
                    review_result=review_result,
                    detail="review rejected, all changes reverted",
                    next_planned_task=next_planned_task,
                )
            review_result = REVIEW_RESULT_APPROVED

        commit_message = autopilot_commit_message(task)
        commit = self._git("commit", "-m", commit_message)
        if not commit.ok:
            self._revert_working_tree()
            return CycleResult(
                status="failed",
                task=task,
                reason=reason,
                files_changed=[path for path, _ in changed],
                checks_run=checks_run,
                review_result=review_result,
                detail="commit failed, all changes reverted: " + commit.tail(),
                next_planned_task=next_planned_task,
            )
        commit_hash = self._git("rev-parse", "HEAD").stdout.strip()

        return CycleResult(
            status="committed",
            task=task,
            reason=reason,
            files_changed=[path for path, _ in changed],
            checks_run=checks_run,
            review_result=review_result,
            commit_hash=commit_hash,
            detail="task completed and committed",
            next_planned_task=next_planned_task,
        )

    def _git(self, *args: str) -> CommandResult:
        command = ("git", *args)
        try:
            assert_git_operation_allowed(command)
        except ProtectedOperationError as error:
            return CommandResult(exit_code=1, stderr=str(error))
        return self.run_command(command, cwd=self.repo_root, timeout=120.0)

    def _current_branch(self) -> str:
        return self._git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()

    def _changed_paths(self) -> list[tuple[str, str]]:
        result = self._git("status", "--porcelain")
        changed: list[tuple[str, str]] = []
        for line in result.stdout.splitlines():
            if len(line) < 4:
                continue
            status = line[:2]
            path = line[3:].strip()
            if " -> " in path:
                path = path.split(" -> ", 1)[1]
            path = path.strip().strip('"')
            if path:
                changed.append((normalize_repo_path(path), status.strip()))
        return changed

    def _is_protected_change(self, path: str, status: str) -> bool:
        if is_protected_path(path):
            return True
        if path.startswith("supabase/migrations/") and status != "??":
            return True
        return False

    def _revert_working_tree(self) -> None:
        self._git("restore", "--source=HEAD", "--staged", "--worktree", ".")
        self._git("clean", "-fd")


def autopilot_commit_message(task: str) -> str:
    cleaned = " ".join(task.split())
    if len(cleaned) > 68:
        cleaned = cleaned[:65].rstrip() + "..."
    return f"Autopilot: {cleaned}"


def build_delegate_packet(task: str, reason: str) -> str:
    lines = [
        "# Autopilot task packet",
        "",
        f"Task: {task}",
        f"Why now: {reason}",
        "",
        "Rules:",
        "- Work only inside this repository working tree.",
        "- Never touch .env files, AGENTS.md, docs/product/autopilot.md,",
        "  fly.toml, Dockerfile, .github/, existing supabase/migrations files,",
        "  or anything holding secrets.",
        "- Do not run git commands; the caller reviews, validates, and commits.",
        "- Keep the change small and truthful; update docs/tests that the",
        "  change makes stale.",
        "- If the task cannot be done safely from inside the working tree,",
        "  change nothing and explain why in your final message.",
    ]
    return "\n".join(lines)
