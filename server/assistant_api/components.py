from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from server.connectors.services import ServiceAction, ServiceConnector, ServiceRegistry


class ComponentKind(StrEnum):
    CONNECTOR = "connector"
    TASK = "task"


@dataclass(frozen=True)
class ComponentAction:
    name: str
    description: str
    requires_approval: bool = False


@dataclass(frozen=True)
class ComponentDefinition:
    id: str
    kind: ComponentKind
    title: str
    description: str
    status: str = "available"
    fields: dict[str, str] = field(default_factory=dict)
    actions: tuple[ComponentAction, ...] = ()

    def summary_line(self) -> str:
        return f"{self.id} [{self.kind.value}] - {self.title} ({self.status})"

    def detail_lines(self) -> list[str]:
        lines = [
            self.title,
            self.description,
            f"status: {self.status}",
        ]

        if self.fields:
            lines.append("fields:")
            lines.extend(f"- {name}: {value}" for name, value in self.fields.items())

        if self.actions:
            lines.append("actions:")
            lines.extend(format_action(action) for action in self.actions)

        return lines


@dataclass
class ComponentRegistry:
    definitions: dict[str, ComponentDefinition] = field(default_factory=dict)

    def register(self, definition: ComponentDefinition) -> None:
        self.definitions[definition.id] = definition

    def list(self, kind: ComponentKind | None = None) -> list[ComponentDefinition]:
        definitions = self.definitions.values()

        if kind is not None:
            definitions = [
                definition for definition in definitions if definition.kind == kind
            ]

        return sorted(definitions, key=lambda definition: definition.id)

    def get(self, component_id: str) -> ComponentDefinition | None:
        return self.definitions.get(component_id)


def connector_component(connector: ServiceConnector) -> ComponentDefinition:
    display_name = connector.name.replace("_", " ").title()
    return ComponentDefinition(
        id=f"connector.{connector.name}",
        kind=ComponentKind.CONNECTOR,
        title=f"{display_name} Connector",
        description=f"Terminal component for the {connector.name} service connector.",
        status="registered",
        fields={
            "service": connector.name,
            "action_count": str(len(connector.actions)),
        },
        actions=tuple(component_action(action) for action in connector.actions),
    )


def component_action(action: ServiceAction) -> ComponentAction:
    return ComponentAction(
        name=action.name,
        description=action.description,
        requires_approval=action.requires_approval,
    )


def build_component_registry(service_registry: ServiceRegistry) -> ComponentRegistry:
    registry = ComponentRegistry()

    for connector in service_registry.all():
        registry.register(connector_component(connector))

    return registry


def format_action(action: ComponentAction) -> str:
    approval = "approval required" if action.requires_approval else "no approval"
    return f"- {action.name}: {action.description} ({approval})"
