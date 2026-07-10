from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
import json
from typing import Protocol


class ServiceResultStatus(StrEnum):
    SUCCESS = "success"
    NEEDS_CONFIG = "needs_config"
    MISSING_INPUT = "missing_input"
    NO_RESULTS = "no_results"
    FAILED = "failed"
    UNSUPPORTED_ACTION = "unsupported_action"


@dataclass(frozen=True)
class ActionParameter:
    name: str
    type: str
    required: bool
    description: str


@dataclass(frozen=True)
class ServiceAction:
    name: str
    description: str
    requires_approval: bool = False
    input_schema_json: str = "{}"
    risk_level: str = ""
    policy_status: str = "allowed"
    approval_mode: str = ""
    parameters: tuple[ActionParameter, ...] = ()

    def __post_init__(self) -> None:
        if self.parameters and self.input_schema_json == "{}":
            object.__setattr__(
                self,
                "input_schema_json",
                action_parameters_schema_json(self.parameters),
            )
            return

        if not self.parameters and self.input_schema_json != "{}":
            object.__setattr__(
                self,
                "parameters",
                action_parameters_from_schema_json(self.input_schema_json),
            )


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


def action_parameters_schema_json(
    parameters: tuple[ActionParameter, ...],
) -> str:
    schema: dict[str, object] = {
        "type": "object",
        "properties": {
            parameter.name: {
                "type": parameter.type,
                "description": parameter.description,
            }
            for parameter in parameters
        },
        "additionalProperties": False,
    }
    required = [parameter.name for parameter in parameters if parameter.required]
    if required:
        schema["required"] = required
    return json.dumps(schema, separators=(",", ":"))


def action_parameters_from_schema_json(
    input_schema_json: str,
) -> tuple[ActionParameter, ...]:
    try:
        schema = json.loads(input_schema_json)
    except (TypeError, json.JSONDecodeError):
        return ()
    if not isinstance(schema, dict):
        return ()

    properties = schema.get("properties")
    if not isinstance(properties, dict):
        return ()
    raw_required = schema.get("required")
    required = {
        str(name)
        for name in raw_required
        if isinstance(name, str)
    } if isinstance(raw_required, list) else set()

    parameters: list[ActionParameter] = []
    for name, raw_spec in properties.items():
        if not isinstance(name, str) or not isinstance(raw_spec, dict):
            continue
        raw_type = raw_spec.get("type", "object")
        if isinstance(raw_type, list):
            parameter_type = "|".join(
                str(value) for value in raw_type if isinstance(value, str)
            ) or "object"
        else:
            parameter_type = str(raw_type) if raw_type else "object"
        description = raw_spec.get("description")
        parameters.append(
            ActionParameter(
                name=name,
                type=parameter_type,
                required=name in required,
                description=description if isinstance(description, str) else "",
            )
        )
    return tuple(parameters)
