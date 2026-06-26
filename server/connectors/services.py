from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol


class ServiceResultStatus(StrEnum):
    SUCCESS = "success"
    NEEDS_CONFIG = "needs_config"
    MISSING_INPUT = "missing_input"
    NO_RESULTS = "no_results"
    FAILED = "failed"
    UNSUPPORTED_ACTION = "unsupported_action"


@dataclass(frozen=True)
class ServiceAction:
    name: str
    description: str
    requires_approval: bool = False
    input_schema_json: str = "{}"
    risk_level: str = ""
    policy_status: str = "allowed"
    approval_mode: str = ""


@dataclass(frozen=True)
class ServiceRequest:
    service_name: str
    action_name: str
    parameters: dict[str, object] = field(default_factory=dict)
    approved: bool = False
    credentials: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ServiceResult:
    summary: str
    data: dict[str, object] = field(default_factory=dict)
    status: ServiceResultStatus = ServiceResultStatus.SUCCESS

    @property
    def ok(self) -> bool:
        return self.status in {
            ServiceResultStatus.SUCCESS,
            ServiceResultStatus.NO_RESULTS,
        }


@dataclass(frozen=True)
class ServiceActivityEvent:
    service_name: str
    action_name: str
    status: str
    summary: str
    user_id: str | None = None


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
