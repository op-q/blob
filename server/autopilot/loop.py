from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

from .backlog import BacklogCandidate, is_owner_gated, ranked_backlog_candidates
from .guardrails import ProtectedPathError, assert_write_allowed


DEFAULT_LOOP_NEXT_ACTION = (
    "Hand the delegation packet to a coding agent, run the validation ladder, "
    "review the result, and commit locally on dev."
)

DEFAULT_LOOP_SCOPE = (
    "Autopilot supervised loop on dev only. Use guardrails before writes; "
    "do not touch protected paths, secrets, deploy/auth/billing policy, or "
    "production infrastructure."
)

PROTECTED_PATH_PATTERN = re.compile(
    r"(?P<path>"
    r"\.env[\w.-]*"
    r"|AGENTS\.md"
    r"|Dockerfile"
    r"|fly\.toml"
    r"|docs/product/autopilot\.md"
    r"|supabase/migrations/[^\s,;)]+"
    r"|server/(?:auth|billing)/[^\s,;)]+"
    r"|\.github/[^\s,;)]+"
    r")"
)


@dataclass
class AutopilotLoopState:
    active: bool = False
    task_id: str = ""
    activity_id: str = ""
    task: str = ""


@dataclass(frozen=True)
class AutopilotSelection:
    candidate: BacklogCandidate | None
    skipped: tuple[str, ...] = ()


def is_autopilot_start_phrase(text: str) -> bool:
    lowered = text.lower()
    start_markers = (
        "keep improving yourself",
        "improve yourself while i",
        "work on yourself while i",
        "autopilot",
    )
    away_markers = ("away", "gone", "asleep", "sleep", "background")
    return any(marker in lowered for marker in start_markers) and (
        any(marker in lowered for marker in away_markers)
        or lowered.startswith("start autopilot")
    )


def is_autopilot_stop_phrase(text: str, *, active: bool) -> bool:
    lowered = text.strip().lower()
    if lowered in {"stop", "pause"}:
        return active
    return lowered in {
        "stop autopilot",
        "pause autopilot",
        "halt autopilot",
        "stop improving yourself",
        "pause improving yourself",
    }


def is_autopilot_summary_phrase(text: str) -> bool:
    lowered = text.lower()
    if "while i was away" in lowered:
        return True
    return "autopilot" in lowered and any(
        marker in lowered for marker in ("summary", "activity", "what happened")
    )


def requested_permission_for_autopilot(text: str) -> str | None:
    lowered = text.lower()
    if "push" in lowered:
        return "push"
    if "pull request" in lowered or " pr" in f" {lowered}" or "draft pr" in lowered:
        return "open_draft_pr"
    return None


def protected_paths_mentioned(text: str) -> list[str]:
    paths = [match.group("path") for match in PROTECTED_PATH_PATTERN.finditer(text)]
    lowered = text.lower()
    if "secret" in lowered or "api key" in lowered:
        paths.append("secrets")
    return paths


def candidate_is_protected(candidate: BacklogCandidate) -> bool:
    paths = protected_paths_mentioned(candidate.task)
    if not paths:
        return False
    try:
        assert_write_allowed(paths)
    except ProtectedPathError:
        return True
    return False


def select_autopilot_candidate(
    *,
    checklist_text: str,
    roadmap_text: str = "",
    save_text: str = "",
    allowed_permissions: set[str] | None = None,
) -> AutopilotSelection:
    skipped: list[str] = []
    allowed = allowed_permissions or set()
    for candidate in ranked_backlog_candidates(
        checklist_text=checklist_text,
        roadmap_text=roadmap_text,
        save_text=save_text,
    ):
        required_permission = requested_permission_for_autopilot(candidate.task)
        if (
            candidate.owner_gated or is_owner_gated(candidate.task)
        ) and required_permission not in allowed:
            skipped.append(f"{candidate.task} (owner-gated)")
            continue
        if candidate.protected or candidate_is_protected(candidate):
            skipped.append(f"{candidate.task} (protected path)")
            continue
        return AutopilotSelection(candidate=candidate, skipped=tuple(skipped))
    return AutopilotSelection(candidate=None, skipped=tuple(skipped))


def read_repo_backlog(root: str | Path) -> tuple[str, str, str]:
    repo_root = Path(root)
    return (
        read_text_if_present(repo_root / "docs/checklist.md"),
        read_text_if_present(repo_root / "docs/product/roadmap.md"),
        read_text_if_present(repo_root / "docs/saves/current-handoff.md"),
    )


def read_text_if_present(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text()
