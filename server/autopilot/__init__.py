"""Autopilot safety helpers."""

from .backlog import (
    BacklogCandidate,
    choose_backlog_task,
    choose_backlog_task_from_repo,
    ranked_backlog_candidates,
)
from .executor import (
    AutopilotExecutor,
    CommandResult,
    CycleResult,
    build_delegate_packet,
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
    is_affirmative,
    is_autopilot_grant_request,
    is_autopilot_grants_list_phrase,
    is_autopilot_revoke_request,
    is_autopilot_start_phrase,
    is_autopilot_stop_phrase,
    is_autopilot_summary_phrase,
    is_negative,
    read_repo_backlog,
    requested_permission_for_autopilot,
    select_autopilot_candidate,
)
from .reviewer import AutopilotReview, AutopilotReviewer

__all__ = [
    "BacklogCandidate",
    "AutopilotExecutor",
    "AutopilotLoopState",
    "AutopilotReview",
    "AutopilotReviewer",
    "CommandResult",
    "CycleResult",
    "DEFAULT_LOOP_NEXT_ACTION",
    "DEFAULT_LOOP_SCOPE",
    "build_delegate_packet",
    "ProtectedOperationError",
    "ProtectedPathError",
    "assert_git_operation_allowed",
    "assert_write_allowed",
    "choose_backlog_task",
    "choose_backlog_task_from_repo",
    "is_affirmative",
    "is_negative",
    "is_protected_path",
    "is_autopilot_grant_request",
    "is_autopilot_grants_list_phrase",
    "is_autopilot_revoke_request",
    "is_autopilot_start_phrase",
    "is_autopilot_stop_phrase",
    "is_autopilot_summary_phrase",
    "ranked_backlog_candidates",
    "read_repo_backlog",
    "requested_permission_for_autopilot",
    "select_autopilot_candidate",
]
