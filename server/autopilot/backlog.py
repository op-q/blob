from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from server.storage import AutopilotActivityRepository

from .guardrails import is_protected_path


OWNER_GATED_MARKERS = (
    "(owner",
    " owner:",
    "deploy",
    "dns",
    " cert",
    "production",
    "push ",
    "push)",
    "fly.io",
    "eas account",
    "secrets",
    "credits",
    "billing",
    "play aab",
)

_CHECKBOX_RE = re.compile(r"^(?P<indent>\s*)-\s+\[(?P<mark>[ xX])\]\s+(?P<text>.*)$")
_LIST_OR_HEADING_RE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+|#{1,6}\s+)")
_PATH_TOKEN_RE = re.compile(r"[A-Za-z0-9_./-]*(?:/|\.[A-Za-z0-9]+)[A-Za-z0-9_./-]*")
_FOLLOWUP_RE = re.compile(r"FOLLOW-?UPS?:\s*(?P<body>.*)", re.IGNORECASE)
_NUMBERED_FOLLOWUP_RE = re.compile(r"\(\d+\)\s*")


@dataclass(frozen=True)
class BacklogCandidate:
    task: str
    source: str
    reason: str
    owner_gated: bool = False
    protected: bool = False


def ranked_backlog_candidates(
    *,
    checklist_text: str,
    roadmap_text: str = "",
    save_text: str = "",
) -> list[BacklogCandidate]:
    candidates: list[BacklogCandidate] = []
    candidates.extend(candidates_from_checklist(checklist_text))
    candidates.extend(candidates_from_roadmap(roadmap_text))
    candidates.extend(candidates_from_save_file(save_text))
    return candidates


def choose_backlog_task(
    *,
    checklist_text: str,
    roadmap_text: str = "",
    save_text: str = "",
    activity_repository: AutopilotActivityRepository | None = None,
    user_id: str | None = None,
) -> BacklogCandidate | None:
    skipped = 0
    for candidate in ranked_backlog_candidates(
        checklist_text=checklist_text,
        roadmap_text=roadmap_text,
        save_text=save_text,
    ):
        if candidate.owner_gated or candidate.protected:
            skipped += 1
            continue
        if activity_repository is not None and user_id is not None:
            reason = candidate.reason
            if skipped:
                reason += (
                    f" Skipped {skipped} higher-ranked owner-gated or "
                    "protected item(s)."
                )
            activity_repository.create(
                user_id=user_id,
                task=candidate.task,
                reason=reason,
                next_planned_task="Generate a delegation packet for this task.",
            )
        return candidate
    return None


def choose_backlog_task_from_repo(
    repo_root: str | Path,
    *,
    activity_repository: AutopilotActivityRepository | None = None,
    user_id: str | None = None,
) -> BacklogCandidate | None:
    root = Path(repo_root)
    return choose_backlog_task(
        checklist_text=(root / "docs/checklist.md").read_text(),
        roadmap_text=(root / "docs/product/roadmap.md").read_text(),
        save_text=(root / "docs/saves/current-handoff.md").read_text(),
        activity_repository=activity_repository,
        user_id=user_id,
    )


def candidates_from_checklist(text: str) -> list[BacklogCandidate]:
    sprint_items: list[tuple[str, str]] = []
    milestone_items: list[tuple[str, str]] = []
    section = ""
    bucket: list[tuple[str, str]] | None = None
    lines = text.splitlines()
    index = 0

    while index < len(lines):
        stripped = lines[index].strip()
        if stripped.startswith("## "):
            section = stripped.lstrip("#").strip()
            lowered = section.lower()
            if lowered.startswith("current sprint"):
                bucket = sprint_items
            elif lowered.startswith("milestone"):
                bucket = milestone_items
            else:
                bucket = None
            index += 1
            continue

        checkbox = _CHECKBOX_RE.match(lines[index])
        if checkbox and checkbox.group("mark") == " " and bucket is not None:
            marker_indent = len(checkbox.group("indent"))
            parts = [checkbox.group("text").strip()]
            lookahead = index + 1
            while lookahead < len(lines):
                continuation = lines[lookahead]
                if not continuation.strip():
                    lookahead += 1
                    continue
                continuation_indent = len(continuation) - len(continuation.lstrip())
                if continuation_indent <= marker_indent:
                    break
                if _CHECKBOX_RE.match(continuation) or _LIST_OR_HEADING_RE.match(
                    continuation
                ):
                    break
                parts.append(continuation.strip())
                lookahead += 1
            task = " ".join(" ".join(parts).split()).rstrip(".")
            if task:
                bucket.append((task, section))
            index = lookahead
            continue

        index += 1

    candidates: list[BacklogCandidate] = []
    for task, item_section in sprint_items + milestone_items:
        candidates.append(
            BacklogCandidate(
                task=task,
                source="docs/checklist.md",
                reason=f"Unchecked checklist item in {item_section or 'the checklist'}.",
                owner_gated=is_owner_gated(task),
                protected=is_protected_task(task),
            )
        )
    return candidates


def candidates_from_roadmap(text: str) -> list[BacklogCandidate]:
    candidates: list[BacklogCandidate] = []
    in_focus = False
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.lower().startswith("## current focus"):
            in_focus = True
            continue
        if in_focus and stripped.startswith("## "):
            break
        if in_focus and stripped.startswith("- "):
            task = stripped[2:].strip()
            candidates.append(
                BacklogCandidate(
                    task=task,
                    source="docs/product/roadmap.md",
                    reason="Roadmap Current Focus item.",
                    owner_gated=is_owner_gated(task),
                    protected=is_protected_task(task),
                )
            )
    return candidates


def candidates_from_save_file(text: str) -> list[BacklogCandidate]:
    candidates: list[BacklogCandidate] = []
    for raw_line in text.splitlines():
        followup = _FOLLOWUP_RE.search(raw_line)
        if not followup:
            continue
        body = followup.group("body").split("|", 1)[0].strip()
        if not body:
            continue
        if _NUMBERED_FOLLOWUP_RE.search(body):
            parts = [
                part.strip()
                for part in _NUMBERED_FOLLOWUP_RE.split(body)
                if part.strip()
            ]
        else:
            parts = [body]
        for part in parts:
            task = " ".join(part.split())
            if not task:
                continue
            candidates.append(
                BacklogCandidate(
                    task=task,
                    source="docs/saves/current-handoff.md",
                    reason="Save-file follow-up.",
                    owner_gated=is_owner_gated(task),
                    protected=is_protected_task(task),
                )
            )
    return candidates


def is_owner_gated(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in OWNER_GATED_MARKERS)


def is_protected_task(text: str) -> bool:
    lowered = text.lower()
    if (
        "supabase/migrations" in lowered
        or "agents.md" in lowered
        or ".env" in lowered
    ):
        return True
    for match in _PATH_TOKEN_RE.finditer(text):
        token = match.group(0).strip("`'\".,;:()[]{}<>")
        if token and is_protected_path(token):
            return True
    return False
