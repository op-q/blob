from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4

from .services import (
    ServiceAction,
    ServiceActivityEvent,
    ServiceConnector,
    ServiceRegistry,
    ServiceRequest,
    ServiceResult,
)


class ConnectorExecutionStatus(StrEnum):
    ALLOWED = "allowed"
    ACTION_BLOCKED = "action_blocked"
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
class ApprovalRequest:
    id: str
    service_name: str
    action_name: str
    parameters: dict[str, object]
    reason: str

    @classmethod
    def from_service_request(
        cls,
        request: ServiceRequest,
        *,
        reason: str,
    ) -> "ApprovalRequest":
        return cls(
            id=str(uuid4()),
            service_name=request.service_name,
            action_name=request.action_name,
            parameters=dict(request.parameters),
            reason=reason,
        )


@dataclass(frozen=True)
class ConnectorExecution:
    decision: ConnectorExecutionDecision
    result: ServiceResult | None = None
    approval_request: ApprovalRequest | None = None
    activity_event: ServiceActivityEvent | None = None


class ConnectorPolicyGate:
    # Services that need no user connection/credential: first-party notes,
    # server-owned providers, and keyless public read APIs.
    internal_services: frozenset[str] = frozenset(
        {"elevenlabs", "local_tts", "notes", "weather"}
    )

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

        if action.policy_status != "allowed":
            return ConnectorExecutionDecision(
                status=ConnectorExecutionStatus.ACTION_BLOCKED,
                connector_name=request.service_name,
                action_name=request.action_name,
                reason=(
                    f"{request.service_name}.{request.action_name} is "
                    f"{action.policy_status}."
                ),
            )

        if action_needs_approval(action) and not request.approved:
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
            approval_request = (
                ApprovalRequest.from_service_request(
                    request,
                    reason=decision.reason,
                )
                if decision.status == ConnectorExecutionStatus.APPROVAL_REQUIRED
                else None
            )
            return ConnectorExecution(
                decision=decision,
                approval_request=approval_request,
                activity_event=activity_event_for_decision(decision),
            )

        try:
            result = connector.run(request)  # type: ignore[union-attr]
        except Exception as error:
            return ConnectorExecution(
                decision=ConnectorExecutionDecision(
                    status=ConnectorExecutionStatus.FAILED,
                    connector_name=request.service_name,
                    action_name=request.action_name,
                    reason=str(error),
                ),
                activity_event=ServiceActivityEvent(
                    service_name=request.service_name,
                    action_name=request.action_name,
                    status=ConnectorExecutionStatus.FAILED.value,
                    summary=str(error),
                ),
            )

        return ConnectorExecution(
            decision=decision,
            result=result,
            activity_event=ServiceActivityEvent(
                service_name=request.service_name,
                action_name=request.action_name,
                status=result.status.value,
                summary=result.summary,
            ),
        )


def connector_action(
    connector: ServiceConnector,
    action_name: str,
) -> ServiceAction | None:
    for action in connector.actions:
        if action.name == action_name:
            return action

    return None


def action_needs_approval(action: ServiceAction) -> bool:
    return action.requires_approval or action.approval_mode == "per_call"


def activity_event_for_decision(
    decision: ConnectorExecutionDecision,
) -> ServiceActivityEvent:
    return ServiceActivityEvent(
        service_name=decision.connector_name,
        action_name=decision.action_name,
        status=decision.status.value,
        summary=decision.reason or decision.status.value,
    )
