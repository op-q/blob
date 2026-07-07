from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
import re
from typing import Protocol
from uuid import uuid4

from server.connectors.notes import NoteRecord, NotesStore


class MemoryKind(StrEnum):
    CONNECTOR = "connector"
    DECISION = "decision"
    FACT = "fact"
    NOTE = "note"
    PREFERENCE = "preference"
    PROFILE = "profile"
    ROUTINE = "routine"


@dataclass(frozen=True)
class MemoryItem:
    id: str
    kind: MemoryKind
    content: str
    confidence: float = 1.0
    source: str = "server"

    def brief_line(self) -> str:
        return f"- {self.kind.value}: {self.content}"


USER_NAME_FACT_PREFIX = "User's name is "


class MemoryRepositoryProtocol(Protocol):
    def upsert(
        self,
        user_id: str,
        kind: str,
        content: str,
        confidence: float = 1.0,
        source: str = "user",
    ) -> object:
        """Store or reactivate a memory item."""

    def list_for_user(
        self,
        user_id: str,
        *,
        status: str = "active",
    ) -> list[object]:
        """List memory records for a user."""

    def search_for_user(
        self,
        user_id: str,
        query: str,
        *,
        limit: int = 8,
    ) -> list[object]:
        """Search memory records for a user."""

    def forget_for_user(self, user_id: str, query: str) -> list[object]:
        """Archive matching memory records and return what changed."""


@dataclass
class MemoryBook:
    items: list[MemoryItem] = field(default_factory=list)
    repository: MemoryRepositoryProtocol | None = None
    user_id: str | None = None

    def bind(
        self,
        repository: MemoryRepositoryProtocol,
        user_id: str,
    ) -> None:
        pending_items = list(self.items)
        self.repository = repository
        self.user_id = user_id
        self.items = [
            memory_item_from_record(record)
            for record in repository.list_for_user(user_id)
        ]

        for item in pending_items:
            self.remember(
                item.kind,
                item.content,
                confidence=item.confidence,
                source=item.source,
            )

    def remember(
        self,
        kind: MemoryKind | str,
        content: str,
        *,
        confidence: float = 1.0,
        source: str = "server",
    ) -> MemoryItem | None:
        cleaned = " ".join(content.strip().split())
        if not cleaned:
            return None

        memory_kind = MemoryKind(kind)
        for item in self.items:
            if item.kind == memory_kind and normalize_memory_text(item.content) == normalize_memory_text(cleaned):
                self._persist(item)
                return item

        record = self._upsert(
            memory_kind,
            cleaned,
            confidence=confidence,
            source=source,
        )
        item = MemoryItem(
            id=record_id(record) or str(uuid4()),
            kind=memory_kind,
            content=cleaned,
            confidence=confidence,
            source=source,
        )
        self.items.append(item)
        return item

    def remember_name(self, name: str) -> MemoryItem | None:
        cleaned = " ".join(name.strip().split())
        if not cleaned:
            return None

        current = self.recall_name()
        if current is not None and current.casefold() != cleaned.casefold():
            self.forget(USER_NAME_FACT_PREFIX)

        return self.remember(MemoryKind.FACT, f"{USER_NAME_FACT_PREFIX}{cleaned}.")

    def recall_name(self) -> str | None:
        for item in self.items:
            if item.kind == MemoryKind.FACT and item.content.startswith(USER_NAME_FACT_PREFIX):
                tail = item.content[len(USER_NAME_FACT_PREFIX):].strip().rstrip(".").strip()
                if tail:
                    return tail
        return None

    def capture_from_exchange(
        self,
        user_text: str,
        assistant_speech: str,
    ) -> list[MemoryItem]:
        captured: list[MemoryItem] = []
        normalized = normalize_memory_text(user_text)

        if dislikes_repeated_wording(normalized):
            captured.extend(
                self._remember_all(
                    (
                        (
                            MemoryKind.PREFERENCE,
                            "User dislikes repeated wording; keep meaning but reshape repeated answers naturally.",
                        ),
                    )
                )
            )

        if rejects_project_framing(normalized):
            captured.extend(
                self._remember_all(
                    (
                        (
                            MemoryKind.PREFERENCE,
                            "Only mention projects when work is truly project-shaped; avoid project framing for routines.",
                        ),
                    )
                )
            )

        if wants_news_alerts(normalized):
            captured.extend(
                self._remember_all(
                    (
                        (
                            MemoryKind.ROUTINE,
                            "User wants live news alerts throughout the day when important news happens.",
                        ),
                        (
                            MemoryKind.DECISION,
                            "News alerts should be treated as a global routine, not a project.",
                        ),
                    )
                )
            )

        if ollama_cloud_works(normalized):
            captured.append(
                self.remember(
                    MemoryKind.CONNECTOR,
                    "Ollama Cloud works for local hosted reasoning.",
                )
            )

        return [item for item in captured if item is not None]

    def brief_for(self, user_text: str, *, limit: int = 6) -> list[str]:
        if not self.items:
            return []

        normalized = normalize_memory_text(user_text)
        scored = [
            (memory_relevance(item, normalized), item)
            for item in self.items
        ]
        relevant = [
            item
            for score, item in sorted(scored, key=lambda pair: pair[0], reverse=True)
            if score > 0
        ]
        return [item.brief_line() for item in relevant[:limit]]

    def summary_lines(self) -> list[str]:
        return [item.brief_line() for item in self.items]

    def search(
        self,
        query: str,
        *,
        kind: MemoryKind | None = None,
        limit: int = 8,
    ) -> list[MemoryItem]:
        normalized_query = normalize_memory_text(query)
        if not normalized_query:
            return []

        records: list[MemoryItem] = list(self.items)
        if self.repository is not None and self.user_id is not None:
            records = unique_memory_items(
                [
                    *records,
                    *[
                        memory_item_from_record(record)
                        for record in self.repository.search_for_user(
                            self.user_id,
                            query,
                            limit=limit,
                        )
                    ],
                ]
            )
        else:
            records = list(self.items)

        matches: list[tuple[int, MemoryItem]] = []
        for item in records:
            if kind is not None and item.kind != kind:
                continue

            item_text = normalize_memory_text(f"{item.kind.value} {item.content} {item.id}")
            if normalized_query not in item_text:
                score = memory_relevance(item, normalized_query)
                if score <= 0:
                    continue
            else:
                score = 10

            matches.append((score, item))

        return [
            item
            for _, item in sorted(matches, key=lambda pair: pair[0], reverse=True)
        ][:limit]

    def forget(self, query: str) -> list[MemoryItem]:
        normalized_query = normalize_memory_text(query)
        if not normalized_query:
            return []

        local_matches = self.search(query, limit=100)
        matched_ids = {item.id for item in local_matches}
        self.items = [
            item
            for item in self.items
            if item.id not in matched_ids
            and normalized_query not in normalize_memory_text(
                f"{item.kind.value} {item.content} {item.id}"
            )
        ]

        remote_matches: list[MemoryItem] = []
        if self.repository is not None and self.user_id is not None:
            remote_matches = [
                memory_item_from_record(record)
                for record in self.repository.forget_for_user(self.user_id, query)
            ]

        return unique_memory_items([*local_matches, *remote_matches])

    def update(
        self,
        query: str,
        content: str,
        *,
        kind: MemoryKind | None = None,
        source: str = "user",
    ) -> MemoryItem | None:
        matches = self.search(query, kind=kind, limit=1)
        if not matches:
            return None

        existing = matches[0]
        self.forget(existing.id)
        return self.remember(
            existing.kind,
            content,
            confidence=existing.confidence,
            source=source,
        )

    def _remember_all(
        self,
        values: tuple[tuple[MemoryKind, str], ...],
    ) -> list[MemoryItem | None]:
        return [
            self.remember(kind, content)
            for kind, content in values
        ]

    def _persist(self, item: MemoryItem) -> None:
        self._upsert(
            item.kind,
            item.content,
            confidence=item.confidence,
            source=item.source,
        )

    def _upsert(
        self,
        kind: MemoryKind,
        content: str,
        *,
        confidence: float,
        source: str,
    ) -> object | None:
        if self.repository is None or self.user_id is None:
            return None

        return self.repository.upsert(
            user_id=self.user_id,
            kind=kind.value,
            content=content,
            confidence=confidence,
            source=source,
        )


@dataclass
class MemoryNotesStore(NotesStore):
    memory_book: MemoryBook

    def create(self, title: str, body: str) -> NoteRecord:
        content = format_note_content(title, body)
        item = self.memory_book.remember(MemoryKind.NOTE, content, source="notes")
        if item is None:
            raise ValueError("note content is required")
        return note_from_memory_item(item)

    def list(self, limit: int = 20) -> list[NoteRecord]:
        notes = [
            note_from_memory_item(item)
            for item in self.memory_book.items
            if item.kind == MemoryKind.NOTE
        ]
        return notes[-limit:]

    def search(self, query: str, limit: int = 8) -> list[NoteRecord]:
        return [
            note_from_memory_item(item)
            for item in self.memory_book.search(
                query,
                kind=MemoryKind.NOTE,
                limit=limit,
            )
        ]

    def append(self, note_id: str, text: str) -> NoteRecord | None:
        existing = self._find(note_id)
        if existing is None:
            return None

        title, body = split_note_content(existing.content)
        separator = "\n" if body else ""
        item = self.memory_book.update(
            existing.id,
            format_note_content(title, f"{body}{separator}{text.strip()}"),
            kind=MemoryKind.NOTE,
            source="notes",
        )
        if item is None:
            return None
        return note_from_memory_item(item)

    def update(self, note_id: str, title: str | None, body: str | None) -> NoteRecord | None:
        existing = self._find(note_id)
        if existing is None:
            return None

        existing_title, existing_body = split_note_content(existing.content)
        item = self.memory_book.update(
            existing.id,
            format_note_content(
                title or existing_title,
                existing_body if body is None else body,
            ),
            kind=MemoryKind.NOTE,
            source="notes",
        )
        if item is None:
            return None
        return note_from_memory_item(item)

    def _find(self, query: str) -> MemoryItem | None:
        matches = self.memory_book.search(query, kind=MemoryKind.NOTE, limit=1)
        if not matches:
            return None
        return matches[0]


def parse_manual_memory(raw_text: str) -> tuple[MemoryKind, str] | None:
    text = raw_text.strip()
    if not text:
        return None

    if ":" in text:
        raw_kind, content = text.split(":", maxsplit=1)
        normalized_kind = normalize_memory_text(raw_kind).replace(" ", "_")
        try:
            return MemoryKind(normalized_kind), content.strip()
        except ValueError:
            return MemoryKind.NOTE, text

    return MemoryKind.NOTE, text


def format_note_content(title: str, body: str) -> str:
    clean_title = " ".join(title.strip().split())
    clean_body = body.strip()
    if not clean_title:
        clean_title = first_note_title(clean_body)
    if not clean_body:
        return clean_title
    return f"{clean_title}: {clean_body}"


def split_note_content(content: str) -> tuple[str, str]:
    if ":" not in content:
        return first_note_title(content), content

    title, body = content.split(":", maxsplit=1)
    return title.strip(), body.strip()


def first_note_title(content: str) -> str:
    cleaned = " ".join(content.strip().split())
    if not cleaned:
        return "Untitled"
    return cleaned[:48]


def note_from_memory_item(item: MemoryItem) -> NoteRecord:
    title, body = split_note_content(item.content)
    return NoteRecord(id=item.id, title=title, body=body)


def normalize_memory_text(text: str) -> str:
    lowered = text.lower().strip()
    lowered = re.sub(r"[^a-z0-9'\s]+", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def memory_item_from_record(record: object) -> MemoryItem:
    return MemoryItem(
        id=str(getattr(record, "id")),
        kind=MemoryKind(str(getattr(record, "kind"))),
        content=str(getattr(record, "content")),
        confidence=float(getattr(record, "confidence", 1.0)),
        source=str(getattr(record, "source", "server")),
    )


def record_id(record: object | None) -> str | None:
    if record is None:
        return None
    return str(getattr(record, "id", "")) or None


def unique_memory_items(items: list[MemoryItem]) -> list[MemoryItem]:
    seen: set[str] = set()
    unique: list[MemoryItem] = []
    for item in items:
        key = f"{item.kind.value}:{normalize_memory_text(item.content)}:{item.id}"
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def dislikes_repeated_wording(normalized_text: str) -> bool:
    return any(
        marker in normalized_text
        for marker in (
            "never should answer the exact same",
            "dont answer the exact same",
            "don't answer the exact same",
            "same sentence",
            "repeat yourself",
            "repeated wording",
            "new sentence",
            "structure a new sentence",
        )
    )


def rejects_project_framing(normalized_text: str) -> bool:
    return "project" in normalized_text and any(
        marker in normalized_text
        for marker in (
            "dont want",
            "don't want",
            "do not want",
            "stop bringing up",
            "why do you bring up",
            "no project",
            "not a project",
        )
    )


def wants_news_alerts(normalized_text: str) -> bool:
    return "news" in normalized_text and any(
        marker in normalized_text
        for marker in (
            "live updates",
            "throughout the day",
            "when they happen",
            "breaking",
            "keep better track",
            "track news",
        )
    )


def ollama_cloud_works(normalized_text: str) -> bool:
    return "cloud works" in normalized_text or (
        "ollama" in normalized_text and "works" in normalized_text
    )


def memory_relevance(item: MemoryItem, normalized_text: str) -> int:
    if item.kind == MemoryKind.PREFERENCE:
        return 4

    item_text = normalize_memory_text(item.content)
    if not normalized_text:
        return 0

    score = 0
    for word in set(normalized_text.split()):
        if len(word) < 4:
            continue
        if word in item_text:
            score += 1

    if item.kind == MemoryKind.ROUTINE and any(
        marker in normalized_text
        for marker in ("routine", "news", "alert", "updates")
    ):
        score += 3

    if item.kind == MemoryKind.CONNECTOR and any(
        marker in normalized_text
        for marker in ("ollama", "model", "cloud", "reasoning")
    ):
        score += 3

    return score
