from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


CONNECTOR_KEYWORDS = {
    "calendar": (
        "calendar",
        "meeting",
        "meetings",
        "schedule",
        "event",
        "events",
        "appointment",
        "appointments",
    ),
    "files": (
        "file",
        "files",
        "document",
        "documents",
        "folder",
        "folders",
        "search",
        "summarize",
        "read this",
    ),
    "github": (
        "github",
        "repo",
        "repository",
        "issue",
        "issues",
        "pull request",
        "pr",
        "bug",
    ),
    "web_search": (
        "web search",
        "internet",
        "online",
        "look up",
        "latest",
        "news",
        "current",
        "search the web",
    ),
    "weather": (
        "weather",
        "forecast",
        "temperature",
        "how hot",
        "how cold",
    ),
}


PERSONALITY_KEYWORDS = (
    "personality",
    "voice",
    "tone",
    "character",
    "temperament",
    "how you talk",
    "who are you",
    "be more",
    "be less",
)

PROJECT_KEYWORDS = (
    "project",
    "repo",
    "repository",
    "app",
    "product",
    "launch",
    "build",
    "workspace",
    "client proposal",
)

TASK_CAPTURE_KEYWORDS = (
    "create task",
    "add task",
    "queue task",
    "queued task",
    "make a task",
    "track this",
    "todo",
    "to-do",
    "plan tasks",
)

NOTE_CAPTURE_KEYWORDS = (
    "create note",
    "add note",
    "take note",
    "note this",
    "write down",
    "remember this",
)

# Routine phrasing only — bare nouns like "news", "timer", or "alarm" used to
# hijack plain statements ("the hard part is background timers") into the
# routine reflex.
GLOBAL_ROUTINE_KEYWORDS = (
    "daily",
    "every day",
    "every morning",
    "every weekday",
    "weekly",
    "remind me",
    "reminder",
    "set a timer",
    "start a timer",
    "set an alarm",
    "news briefing",
    "track news",
    "news every",
    "track of the news",
    "news updates",
    "news alerts",
)


class WorkScope(StrEnum):
    NONE = "none"
    PROJECT = "project"
    QUEUED_TASK = "queued_task"
    GLOBAL_ROUTINE = "global_routine"
    NOTE = "note"
    STANDALONE = "standalone"


@dataclass(frozen=True)
class IntentAnalysis:
    text: str
    likely_services: tuple[str, ...] = ()
    wants_personality_design: bool = False
    work_scope: WorkScope = WorkScope.NONE
    explicit_work_capture: bool = False

    def context_lines(self) -> list[str]:
        lines: list[str] = []

        if self.likely_services:
            services = ", ".join(self.likely_services)
            lines.append(f"Likely connector need: {services}.")
        else:
            lines.append("No connector need detected by server intent analysis.")

        if self.wants_personality_design:
            lines.append("The user is discussing Blob's personality or voice.")

        lines.append(work_scope_context_line(self.work_scope, self.explicit_work_capture))

        return lines


def analyze_intent(text: str, available_services: list[str]) -> IntentAnalysis:
    normalized = text.lower()
    likely_services = tuple(
        service_name
        for service_name in available_services
        if service_matches(service_name, normalized)
    )

    return IntentAnalysis(
        text=text,
        likely_services=likely_services,
        wants_personality_design=includes_any(normalized, PERSONALITY_KEYWORDS),
        work_scope=classify_work_scope(normalized),
        explicit_work_capture=includes_any(
            normalized,
            TASK_CAPTURE_KEYWORDS + NOTE_CAPTURE_KEYWORDS,
        ),
    )


def service_matches(service_name: str, normalized_text: str) -> bool:
    return includes_any(normalized_text, CONNECTOR_KEYWORDS.get(service_name, ()))


def includes_any(value: str, needles: tuple[str, ...]) -> bool:
    return any(needle in value for needle in needles)


def classify_work_scope(normalized_text: str) -> WorkScope:
    if includes_any(normalized_text, NOTE_CAPTURE_KEYWORDS):
        return WorkScope.NOTE

    if includes_any(normalized_text, TASK_CAPTURE_KEYWORDS):
        return WorkScope.QUEUED_TASK

    if includes_any(normalized_text, GLOBAL_ROUTINE_KEYWORDS):
        return WorkScope.GLOBAL_ROUTINE

    if includes_any(normalized_text, PROJECT_KEYWORDS):
        return WorkScope.PROJECT

    if looks_like_standalone_question(normalized_text):
        return WorkScope.STANDALONE

    return WorkScope.NONE


def looks_like_standalone_question(normalized_text: str) -> bool:
    return normalized_text.endswith("?") and not includes_any(
        normalized_text,
        PROJECT_KEYWORDS + TASK_CAPTURE_KEYWORDS + NOTE_CAPTURE_KEYWORDS,
    )


def work_scope_context_line(
    work_scope: WorkScope,
    explicit_work_capture: bool,
) -> str:
    if work_scope == WorkScope.PROJECT:
        return (
            "Work scope: likely project-shaped. Lightly suggest using a project only "
            "if durable context would help."
        )

    if work_scope == WorkScope.QUEUED_TASK:
        return "Work scope: queued task capture requested."

    if work_scope == WorkScope.NOTE:
        return "Work scope: note capture requested."

    if work_scope == WorkScope.GLOBAL_ROUTINE:
        return "Work scope: standalone global routine. Do not recommend a project."

    if work_scope == WorkScope.STANDALONE:
        return "Work scope: standalone conversation. Do not recommend a project or task."

    if explicit_work_capture:
        return "Work scope: work capture requested."

    return "Work scope: no durable work structure detected."
