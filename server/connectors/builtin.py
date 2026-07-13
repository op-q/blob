from __future__ import annotations

from dataclasses import dataclass

from .calendar import GoogleCalendarConnector
from .codex_cloud import CodexCloudConnector
from .elevenlabs import ElevenLabsConnector
from .github import GitHubConnector
from .local_tts import LocalTtsConnector
from .notes import NotesConnector, NotesStore
from .rss import RssConnector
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
        LocalTtsConnector(),
        GoogleCalendarConnector(),
        WeatherConnector(),
        RssConnector(),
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
        GitHubConnector(),
        NotesConnector(store=notes_store) if notes_store is not None else NotesConnector(),
        BraveSearchConnector(),
    )
