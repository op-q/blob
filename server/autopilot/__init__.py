"""Autopilot safety helpers."""

from .backlog import (
    BacklogCandidate,
    choose_backlog_task,
    choose_backlog_task_from_repo,
    ranked_backlog_candidates,
)
from .guardrails import (
    ProtectedOperationError,
    ProtectedPathError,
    assert_git_operation_allowed,
    assert_write_allowed,
    is_protected_path,
)

__all__ = [
    "BacklogCandidate",
    "ProtectedOperationError",
    "ProtectedPathError",
    "assert_git_operation_allowed",
    "assert_write_allowed",
    "choose_backlog_task",
    "choose_backlog_task_from_repo",
    "is_protected_path",
    "ranked_backlog_candidates",
]
