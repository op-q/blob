from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class ActionStyle(StrEnum):
    SUCCESS = "success"
    NEUTRAL = "neutral"
    DANGER = "danger"


class IconName(StrEnum):
    CALENDAR = "calendar"
    FILES = "files"
    GITHUB = "github"
    INFO = "info"


@dataclass(frozen=True)
class PillButton:
    label: str
    action: str
    style: ActionStyle = ActionStyle.NEUTRAL


@dataclass(frozen=True)
class UIBlock:
    type: str
    title: str
    body: str
    icon: IconName = IconName.INFO
    buttons: tuple[PillButton, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, object]:
        return {
            "type": self.type,
            "title": self.title,
            "body": self.body,
            "icon": self.icon.value,
            "buttons": [
                {
                    "label": button.label,
                    "action": button.action,
                    "style": button.style.value,
                }
                for button in self.buttons
            ],
        }


def connector_prompt(service_name: str) -> UIBlock:
    icon = IconName(service_name) if service_name in IconName._value2member_map_ else IconName.INFO
    title = f"Connect {service_name.title()}"
    return UIBlock(
        type="connector_prompt",
        title=title,
        body=f"Connect {service_name} so Blob can use it after approval.",
        icon=icon,
        buttons=(
            PillButton(
                label="Connect",
                action=f"connect.{service_name}",
                style=ActionStyle.SUCCESS,
            ),
            PillButton(
                label="Cancel",
                action="cancel",
                style=ActionStyle.NEUTRAL,
            ),
        ),
    )
