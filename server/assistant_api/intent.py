from __future__ import annotations

from dataclasses import dataclass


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


@dataclass(frozen=True)
class IntentAnalysis:
    text: str
    likely_services: tuple[str, ...] = ()
    wants_personality_design: bool = False

    def context_lines(self) -> list[str]:
        lines: list[str] = []

        if self.likely_services:
            services = ", ".join(self.likely_services)
            lines.append(f"Likely connector need: {services}.")

        if self.wants_personality_design:
            lines.append("The user is discussing Blob's personality or voice.")

        if not lines:
            lines.append("No connector need detected by server intent analysis.")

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
    )


def service_matches(service_name: str, normalized_text: str) -> bool:
    return includes_any(normalized_text, CONNECTOR_KEYWORDS.get(service_name, ()))


def includes_any(value: str, needles: tuple[str, ...]) -> bool:
    return any(needle in value for needle in needles)
