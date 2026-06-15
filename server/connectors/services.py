from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class ServiceAction:
    name: str
    description: str
    requires_approval: bool = False


@dataclass(frozen=True)
class ServiceRequest:
    service_name: str
    action_name: str
    parameters: dict[str, object] = field(default_factory=dict)
    approved: bool = False


@dataclass(frozen=True)
class ServiceResult:
    summary: str
    data: dict[str, object] = field(default_factory=dict)


class ServiceConnector(Protocol):
    name: str
    actions: tuple[ServiceAction, ...]

    def run(self, request: ServiceRequest) -> ServiceResult:
        """Run a service action after the server has allowed it."""


@dataclass
class ServiceRegistry:
    connectors: dict[str, ServiceConnector] = field(default_factory=dict)

    def register(self, connector: ServiceConnector) -> None:
        self.connectors[connector.name] = connector

    def names(self) -> list[str]:
        return sorted(self.connectors)

    def all(self) -> list[ServiceConnector]:
        return [self.connectors[name] for name in self.names()]

    def get(self, name: str) -> ServiceConnector | None:
        return self.connectors.get(name)
