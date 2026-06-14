from __future__ import annotations

from dataclasses import dataclass

from .services import ServiceAction, ServiceConnector, ServiceRequest, ServiceResult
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


def default_connectors() -> tuple[ServiceConnector, ...]:
    return (
        StaticConnector(
            name="calendar",
            actions=(
                ServiceAction(
                    name="list_events",
                    description="Read upcoming calendar events.",
                ),
                ServiceAction(
                    name="create_event",
                    description="Create a new calendar event.",
                    requires_approval=True,
                ),
            ),
        ),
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
        BraveSearchConnector(),
    )
