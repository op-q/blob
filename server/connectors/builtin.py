from __future__ import annotations

from dataclasses import dataclass

from .calendar import GoogleCalendarConnector
from .codex_cloud import CodexCloudConnector
from .elevenlabs import ElevenLabsConnector
from .notes import NotesConnector, NotesStore
from .services import ServiceAction, ServiceConnector, ServiceRequest, ServiceResult
from .weather import WeatherConnector
from .web_search import BraveSearchConnector


@dataclass(frozen=True)
class StaticConnector:
    name: str
    actions: tuple[ServiceAction, ...]

    def run(self, request: ServiceRequest) -> ServiceResult:
        return ServiceResult(
            summary=f"{self.name}.{request.action_name} is not implemented yet.",
            data={"parameters": request.parameters},
        )


def default_connectors(
    notes_store: NotesStore | None = None,
) -> tuple[ServiceConnector, ...]:
    return (
        CodexCloudConnector(),
        ElevenLabsConnector(),
        GoogleCalendarConnector(),
        WeatherConnector(),
        StaticConnector(
            name="files",
            actions=(
                ServiceAction(
                    name="search",
                    description="Search readable files.",
                ),
                ServiceAction(
                    name="summarize",
                    description="Summarize a selected file.",
                ),
            ),
        ),
        StaticConnector(
            name="github",
            actions=(
                ServiceAction(
                    name="list_issues",
                    description="Read repository issues.",
                ),
                ServiceAction(
                    name="create_issue",
                    description="Create a repository issue.",
                    requires_approval=True,
                ),
            ),
        ),
        NotesConnector(store=notes_store) if notes_store is not None else NotesConnector(),
        BraveSearchConnector(),
    )
