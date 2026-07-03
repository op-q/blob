from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from server.storage import AutopilotActivityRepository


OWNER_GATED_MARKERS = (
    "(owner",
    " owner:",
    "deploy",
    "dns",
    "production",
    "push ",
    "push)",
    "fly.io",
    "eas account",
    "secrets",
)


@dataclass(frozen=True)
class BacklogCandidate:
    task: str
    source: str
    reason: str
    owner_gated: bool = False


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
    for candidate in ranked_backlog_candidates(
        checklist_text=checklist_text,
        roadmap_text=roadmap_text,
        save_text=save_text,
    ):
        if candidate.owner_gated:
            continue
        if activity_repository is not None and user_id is not None:
            activity_repository.create(
                user_id=user_id,
                task=candidate.task,
                reason=candidate.reason,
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
        save_text=(root / "docs/saves/blob-version-history.md").read_text(),
        activity_repository=activity_repository,
        user_id=user_id,
    )


def candidates_from_checklist(text: str) -> list[BacklogCandidate]:
    candidates: list[BacklogCandidate] = []
    section = ""
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("## "):
            section = stripped.lstrip("#").strip()
            continue
        if "- [ ]" not in stripped:
            continue
        task = stripped.split("- [ ]", maxsplit=1)[1].strip().rstrip(".")
        if not task:
            continue
        candidates.append(
            BacklogCandidate(
                task=task,
                source="docs/checklist.md",
                reason=f"Unchecked checklist item in {section or 'the checklist'}.",
                owner_gated=is_owner_gated(task),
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
                )
            )
    return candidates


def candidates_from_save_file(text: str) -> list[BacklogCandidate]:
    candidates: list[BacklogCandidate] = []
    for raw_line in text.splitlines():
        if "FOLLOW-UP" not in raw_line and "FOLLOW-UPS" not in raw_line:
            continue
        task = raw_line.strip().lstrip("|").strip()
        candidates.append(
            BacklogCandidate(
                task=task,
                source="docs/saves/blob-version-history.md",
                reason="Save-file follow-up.",
                owner_gated=is_owner_gated(task),
            )
        )
    return candidates


def is_owner_gated(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in OWNER_GATED_MARKERS)
