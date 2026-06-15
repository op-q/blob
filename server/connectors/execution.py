from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from .services import (
    ServiceAction,
    ServiceConnector,
    ServiceRegistry,
    ServiceRequest,
    ServiceResult,
)


class ConnectorExecutionStatus(StrEnum):
    ALLOWED = "allowed"
    APPROVAL_REQUIRED = "approval_required"
    ACTION_NOT_FOUND = "action_not_found"
    CONNECTOR_NOT_FOUND = "connector_not_found"
    CONNECTION_REQUIRED = "connection_required"
    FAILED = "failed"


@dataclass(frozen=True)
class ConnectorExecutionDecision:
    status: ConnectorExecutionStatus
    connector_name: str
    action_name: str
    reason: str = ""

    @property
    def allowed(self) -> bool:
        return self.status == ConnectorExecutionStatus.ALLOWED


@dataclass(frozen=True)
class ConnectorExecution:
    decision: ConnectorExecutionDecision
    result: ServiceResult | None = None


class ConnectorPolicyGate:
    internal_services: frozenset[str] = frozenset({"notes"})

    def evaluate(
        self,
        connector: ServiceConnector | None,
        request: ServiceRequest,
        connected_services: set[str] | frozenset[str] = frozenset(),
    ) -> ConnectorExecutionDecision:
        if connector is None:
            return ConnectorExecutionDecision(
                status=ConnectorExecutionStatus.CONNECTOR_NOT_FOUND,
                connector_name=request.service_name,
                action_name=request.action_name,
                reason=f"{request.service_name} is not registered.",
            )

        if (
            request.service_name not in self.internal_services
            and request.service_name not in connected_services
        ):
            return ConnectorExecutionDecision(
                status=ConnectorExecutionStatus.CONNECTION_REQUIRED,
                connector_name=request.service_name,
                action_name=request.action_name,
                reason=(
                    f"{request.service_name} is not connected. The user must "
                    "click Connect before Blob can use this service."
                ),
            )

        action = connector_action(connector, request.action_name)
        if action is None:
            return ConnectorExecutionDecision(
                status=ConnectorExecutionStatus.ACTION_NOT_FOUND,
                connector_name=request.service_name,
                action_name=request.action_name,
                reason=f"{request.service_name}.{request.action_name} is not registered.",
            )

        if action.requires_approval and not request.approved:
            return ConnectorExecutionDecision(
                status=ConnectorExecutionStatus.APPROVAL_REQUIRED,
                connector_name=request.service_name,
                action_name=request.action_name,
                reason=(
                    f"{request.service_name}.{request.action_name} needs approval "
                    "before execution."
                ),
            )

        return ConnectorExecutionDecision(
            status=ConnectorExecutionStatus.ALLOWED,
            connector_name=request.service_name,
            action_name=request.action_name,
        )


@dataclass
class ConnectorExecutor:
    registry: ServiceRegistry
    policy_gate: ConnectorPolicyGate = field(default_factory=ConnectorPolicyGate)
    connected_services: set[str] = field(default_factory=set)

    def execute(self, request: ServiceRequest) -> ConnectorExecution:
        connector = self.registry.get(request.service_name)
        decision = self.policy_gate.evaluate(
            connector,
            request,
            connected_services=self.connected_services,
        )
        if not decision.allowed:
            return ConnectorExecution(decision=decision)

        try:
            result = connector.run(request)  # type: ignore[union-attr]
        except Exception as error:
            return ConnectorExecution(
                decision=ConnectorExecutionDecision(
                    status=ConnectorExecutionStatus.FAILED,
                    connector_name=request.service_name,
                    action_name=request.action_name,
                    reason=str(error),
                )
            )

        return ConnectorExecution(decision=decision, result=result)


def connector_action(
    connector: ServiceConnector,
    action_name: str,
) -> ServiceAction | None:
    for action in connector.actions:
        if action.name == action_name:
            return action

    return None
