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
from .loop import (
    AutopilotLoopState,
    DEFAULT_LOOP_NEXT_ACTION,
    DEFAULT_LOOP_SCOPE,
    is_autopilot_start_phrase,
    is_autopilot_stop_phrase,
    is_autopilot_summary_phrase,
    read_repo_backlog,
    requested_permission_for_autopilot,
    select_autopilot_candidate,
)

__all__ = [
    "BacklogCandidate",
    "AutopilotLoopState",
    "DEFAULT_LOOP_NEXT_ACTION",
    "DEFAULT_LOOP_SCOPE",
    "ProtectedOperationError",
    "ProtectedPathError",
    "assert_git_operation_allowed",
    "assert_write_allowed",
    "choose_backlog_task",
    "choose_backlog_task_from_repo",
    "is_protected_path",
    "is_autopilot_start_phrase",
    "is_autopilot_stop_phrase",
    "is_autopilot_summary_phrase",
    "ranked_backlog_candidates",
    "read_repo_backlog",
    "requested_permission_for_autopilot",
    "select_autopilot_candidate",
]
