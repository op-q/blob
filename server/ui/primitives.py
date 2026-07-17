from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol, runtime_checkable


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


@runtime_checkable
class Block(Protocol):
    """Anything that can serialize itself into the `blocks` response channel."""

    def as_dict(self) -> dict[str, object]: ...


@dataclass(frozen=True)
class NewsCard:
    title: str
    source: str
    summary: str
    expanded_body: str
    url: str | None = None
    thumbnail: str | None = None
    published_at: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "type": "news_card",
            "title": self.title,
            "source": self.source,
            "summary": self.summary,
            "expanded_body": self.expanded_body,
            "url": self.url,
            "thumbnail": self.thumbnail,
            "published_at": self.published_at,
        }


@dataclass(frozen=True)
class MeterBlock:
    label: str
    value: float
    max: float
    unit: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "type": "meter",
            "label": self.label,
            "value": self.value,
            "max": self.max,
            "unit": self.unit,
        }


@dataclass(frozen=True)
class StatBlock:
    label: str
    value: str
    trend: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "type": "stat",
            "label": self.label,
            "value": self.value,
            "trend": self.trend,
        }


@dataclass(frozen=True)
class FeedBlock:
    """Container that stacks child blocks into one scrollable feed/section."""

    children: tuple[Block, ...]
    title: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "type": "feed",
            "title": self.title,
            "children": [child.as_dict() for child in self.children],
        }


@dataclass(frozen=True)
class ChoiceItem:
    """One pickable row. `id` is the number the user says or types."""

    id: str
    label: str
    detail: str | None = None
    status: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "label": self.label,
            "detail": self.detail,
            "status": self.status,
        }


@dataclass(frozen=True)
class ChoiceListBlock:
    """Numbered options the user answers by saying/typing a number or label.

    Read-only on clients by design: selection happens through the conversation,
    not through tap handlers.
    """

    items: tuple[ChoiceItem, ...]
    title: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "type": "choice_list",
            "title": self.title,
            "items": [item.as_dict() for item in self.items],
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
        ),
    )
