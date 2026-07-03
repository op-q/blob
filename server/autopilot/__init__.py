"""Autopilot safety helpers."""

from .guardrails import (
    ProtectedOperationError,
    ProtectedPathError,
    assert_git_operation_allowed,
    assert_write_allowed,
    is_protected_path,
)

__all__ = [
    "ProtectedOperationError",
    "ProtectedPathError",
    "assert_git_operation_allowed",
    "assert_write_allowed",
    "is_protected_path",
]
