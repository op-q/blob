from __future__ import annotations

import re

from server.storage import QueuedTaskRecord
from server.ui import FeedBlock, StatBlock


_ADD_PATTERNS = (
    re.compile(
        r"^(?:please\s+)?(?:add|put)\s+(?:task\s+)?(.+?)\s+"
        r"(?:to|on)\s+(?:my\s+|the\s+)?(?:task\s+)?queue$",
        re.IGNORECASE,
    ),
    re.compile(r"^(?:please\s+)?queue\s+(?:up\s+)?(?:task\s+)?(.+)$", re.IGNORECASE),
    re.compile(r"^(?:please\s+)?add\s+task\s+(.+)$", re.IGNORECASE),
)
_COMPLETE_PATTERNS = (
    re.compile(r"^(?:complete|finish)\s+(?:queued\s+)?task\s+(.+)$", re.IGNORECASE),
    re.compile(
        r"^mark\s+(?:queued\s+)?task\s+(.+?)\s+(?:as\s+)?(?:done|complete)$",
        re.IGNORECASE,
    ),
)
_CANCEL_PATTERNS = (
    re.compile(
        r"^(?:cancel|remove|delete)\s+(?:queued\s+)?task\s+(.+?)"
        r"(?:\s+from\s+(?:my\s+|the\s+)?(?:task\s+)?queue)?$",
        re.IGNORECASE,
    ),
)
_TASK_SCHEDULE_PATTERN = re.compile(
    r"^(?:please\s+)?schedule\s+(?:queued\s+)?task\s+(.+?)\s+for\s+(.+)$",
    re.IGNORECASE,
)
_LIST_PHRASES = {
    "queue",
    "task queue",
    "show queue",
    "show my queue",
    "show the queue",
    "show my task queue",
    "list queue",
    "list my queue",
    "list tasks",
    "list queued tasks",
    "what is in my queue",
    "what's in my queue",
    "whats in my queue",
    "what is in the queue",
    "what's in the queue",
    "whats in the queue",
    "what tasks are queued",
}
_BANKED_LIST_PHRASES = {
    "what is banked",
    "what's banked",
    "whats banked",
    "show banked tasks",
    "show my banked tasks",
    "list banked tasks",
}
_BANKED_RUN_PATTERN = re.compile(
    r"^(?:please\s+)?run\s+(?:banked\s+)?task\s+#?(\d+)$",
    re.IGNORECASE,
)


def parse_queue_command(text: str) -> tuple[str, str] | None:
    cleaned = " ".join(text.strip().rstrip("?.!").split())
    command = cleaned.lower()
    if command in _LIST_PHRASES:
        return "list", ""

    for pattern in _ADD_PATTERNS:
        match = pattern.match(cleaned)
        if match is not None:
            title = match.group(1).strip()
            return ("add", title) if title else None

    for pattern in _COMPLETE_PATTERNS:
        match = pattern.match(cleaned)
        if match is not None:
            reference = match.group(1).strip()
            return ("complete", reference) if reference else None

    for pattern in _CANCEL_PATTERNS:
        match = pattern.match(cleaned)
        if match is not None:
            reference = match.group(1).strip()
            return ("cancel", reference) if reference else None

    return None


def parse_task_schedule_request(text: str) -> tuple[str, str] | None:
    cleaned = " ".join(text.strip().rstrip("?.!").split())
    match = _TASK_SCHEDULE_PATTERN.match(cleaned)
    if match is None:
        return None
    reference = match.group(1).strip()
    when = match.group(2).strip()
    if not reference or not when:
        return None
    return reference, when


def is_banked_tasks_request(text: str) -> bool:
    command = " ".join(text.strip().rstrip("?.!").lower().split())
    return command in _BANKED_LIST_PHRASES


def parse_banked_task_run_request(text: str) -> int | None:
    cleaned = " ".join(text.strip().rstrip("?.!").split())
    match = _BANKED_RUN_PATTERN.match(cleaned)
    if match is None:
        return None
    return int(match.group(1))


def task_schedule_capture_text(title: str, when: str) -> str:
    normalized_when = re.sub(
        r"\b(today|tomorrow|next\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))\s+"
        r"(?=\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?))",
        r"\1 at ",
        when,
        flags=re.IGNORECASE,
    )
    return f"remind me to {title} {normalized_when}"


def queued_task_matches(
    reference: str,
    tasks: list[QueuedTaskRecord],
) -> list[QueuedTaskRecord]:
    cleaned = reference.strip().strip("#").strip()
    cleaned = re.sub(r"^(?:the\s+)?(?:queued\s+)?task\s+", "", cleaned, flags=re.IGNORECASE)
    if cleaned.isdigit():
        index = int(cleaned) - 1
        return [tasks[index]] if 0 <= index < len(tasks) else []

    normalized = cleaned.casefold()
    exact = [task for task in tasks if task.title.casefold() == normalized]
    if exact:
        return exact
    return [task for task in tasks if normalized in task.title.casefold()]


def split_task_payload(payload: str) -> tuple[str, str]:
    if ":" not in payload:
        return payload.strip(), ""
    title, detail = payload.split(":", 1)
    return title.strip(), detail.strip()


def format_queued_task(task: QueuedTaskRecord, *, index: int | None = None) -> str:
    prefix = f"{index}. " if index is not None else ""
    detail = f" — {task.detail}" if task.detail else ""
    return f"{prefix}{task.title}{detail} [{task.status}]"


def format_task_queue(tasks: list[QueuedTaskRecord]) -> str:
    if not tasks:
        return "No queued tasks."
    return "\n".join(
        format_queued_task(task, index=index)
        for index, task in enumerate(tasks, start=1)
    )


def task_queue_blocks(
    tasks: list[QueuedTaskRecord],
    *,
    title: str = "Task queue",
) -> tuple[dict[str, object], ...]:
    if not tasks:
        children = (StatBlock(label="Queued tasks", value="0"),)
    else:
        children = tuple(
            StatBlock(
                label=f"Task {index}",
                value=task.title,
                trend=_task_trend(task),
            )
            for index, task in enumerate(tasks, start=1)
        )
    return (FeedBlock(title=title, children=children).as_dict(),)


def _task_trend(task: QueuedTaskRecord) -> str:
    parts = [task.status]
    if task.detail:
        parts.append(task.detail)
    return " · ".join(parts)
