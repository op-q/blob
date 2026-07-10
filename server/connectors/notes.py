from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol
from uuid import uuid4

from .services import (
    ActionParameter,
    ServiceAction,
    ServiceRequest,
    ServiceResult,
    ServiceResultStatus,
)


@dataclass(frozen=True)
class NoteRecord:
    id: str
    title: str
    body: str

    def summary_line(self) -> str:
        preview = " ".join(self.body.strip().split())
        if len(preview) > 80:
            preview = f"{preview[:77]}..."
        if preview:
            return f"{self.id[:8]} - {self.title}: {preview}"
        return f"{self.id[:8]} - {self.title}"


class NotesStore(Protocol):
    def create(self, title: str, body: str) -> NoteRecord:
        """Create a note."""

    def list(self, limit: int = 20) -> list[NoteRecord]:
        """List notes."""

    def search(self, query: str, limit: int = 8) -> list[NoteRecord]:
        """Search notes."""

    def append(self, note_id: str, text: str) -> NoteRecord | None:
        """Append text to a note."""

    def update(self, note_id: str, title: str | None, body: str | None) -> NoteRecord | None:
        """Update a note."""


@dataclass
class InMemoryNotesStore:
    notes: list[NoteRecord] = field(default_factory=list)

    def create(self, title: str, body: str) -> NoteRecord:
        note = NoteRecord(
            id=str(uuid4()),
            title=title.strip() or first_title(body),
            body=body.strip(),
        )
        self.notes.append(note)
        return note

    def list(self, limit: int = 20) -> list[NoteRecord]:
        return self.notes[-limit:]

    def search(self, query: str, limit: int = 8) -> list[NoteRecord]:
        normalized_query = normalize_note_text(query)
        if not normalized_query:
            return []

        matches = [
            note
            for note in self.notes
            if normalized_query in normalize_note_text(f"{note.id} {note.title} {note.body}")
        ]
        return matches[:limit]

    def append(self, note_id: str, text: str) -> NoteRecord | None:
        index, note = self._find(note_id)
        if note is None:
            return None

        separator = "\n" if note.body else ""
        updated = NoteRecord(
            id=note.id,
            title=note.title,
            body=f"{note.body}{separator}{text.strip()}",
        )
        self.notes[index] = updated
        return updated

    def update(self, note_id: str, title: str | None, body: str | None) -> NoteRecord | None:
        index, note = self._find(note_id)
        if note is None:
            return None

        updated = NoteRecord(
            id=note.id,
            title=(title or note.title).strip(),
            body=note.body if body is None else body.strip(),
        )
        self.notes[index] = updated
        return updated

    def _find(self, query: str) -> tuple[int, NoteRecord | None]:
        normalized_query = normalize_note_text(query)
        for index, note in enumerate(self.notes):
            if note.id.startswith(query) or normalized_query in normalize_note_text(
                f"{note.title} {note.body}"
            ):
                return index, note
        return -1, None


@dataclass
class NotesConnector:
    store: NotesStore = field(default_factory=InMemoryNotesStore)
    name: str = "notes"
    actions: tuple[ServiceAction, ...] = (
        ServiceAction(
            name="create",
            description="Create a standalone note.",
            parameters=(
                ActionParameter("title", "string", False, "Optional note title."),
                ActionParameter(
                    "body",
                    "string",
                    False,
                    "Optional note body; title or body must be provided.",
                ),
            ),
        ),
        ServiceAction(
            name="search",
            description="Search notes.",
            parameters=(
                ActionParameter("query", "string", True, "Words to find in notes."),
                ActionParameter("limit", "integer", False, "Maximum notes to return."),
            ),
        ),
        ServiceAction(
            name="list",
            description="List recent notes.",
            parameters=(
                ActionParameter("limit", "integer", False, "Maximum notes to return."),
            ),
        ),
        ServiceAction(
            name="append",
            description="Append text to an existing note.",
            parameters=(
                ActionParameter(
                    "note_id",
                    "string",
                    True,
                    "Note id prefix or words matching the note.",
                ),
                ActionParameter("text", "string", True, "Text to append."),
            ),
        ),
        ServiceAction(
            name="update",
            description="Replace an existing note title or body.",
            parameters=(
                ActionParameter(
                    "note_id",
                    "string",
                    True,
                    "Note id prefix or words matching the note.",
                ),
                ActionParameter("title", "string", False, "Replacement title."),
                ActionParameter(
                    "body",
                    "string",
                    False,
                    "Replacement body; title or body must be provided.",
                ),
            ),
        ),
    )

    def run(self, request: ServiceRequest) -> ServiceResult:
        if request.action_name == "create":
            title = str(request.parameters.get("title") or "").strip()
            body = str(request.parameters.get("body") or "").strip()
            if not title and not body:
                return missing_note_input("notes.create needs a title or body.")

            note = self.store.create(title=title, body=body)
            return notes_result(f'Created note "{note.title}".', [note])

        if request.action_name == "search":
            query = str(request.parameters.get("query") or "").strip()
            if not query:
                return missing_note_input("notes.search needs a query.")

            notes = self.store.search(
                query=query,
                limit=int(request.parameters.get("limit") or 8),
            )
            return notes_result(format_note_count("Found", notes), notes)

        if request.action_name == "list":
            notes = self.store.list(limit=int(request.parameters.get("limit") or 20))
            return notes_result(format_note_count("Listed", notes), notes)

        if request.action_name == "append":
            note_id = str(request.parameters.get("note_id") or "").strip()
            text = str(request.parameters.get("text") or "").strip()
            if not note_id or not text:
                return missing_note_input("notes.append needs a note id/query and text.")

            note = self.store.append(note_id=note_id, text=text)
            if note is None:
                return missing_note_input(f'No note matched "{note_id}".')
            return notes_result(f'Appended to note "{note.title}".', [note])

        if request.action_name == "update":
            note_id = str(request.parameters.get("note_id") or "").strip()
            title = optional_string(request.parameters.get("title"))
            body = optional_string(request.parameters.get("body"))
            if not note_id or (title is None and body is None):
                return missing_note_input("notes.update needs a note id/query and new text.")

            note = self.store.update(note_id=note_id, title=title, body=body)
            if note is None:
                return missing_note_input(f'No note matched "{note_id}".')
            return notes_result(f'Updated note "{note.title}".', [note])

        return ServiceResult(
            summary=f"notes.{request.action_name} is not implemented.",
            data={"error": "unknown_action"},
            status=ServiceResultStatus.UNSUPPORTED_ACTION,
        )


def notes_result(summary: str, notes: list[NoteRecord]) -> ServiceResult:
    return ServiceResult(
        summary=summary,
        data={
            "notes": [
                {
                    "id": note.id,
                    "title": note.title,
                    "body": note.body,
                    "summary": note.summary_line(),
                }
                for note in notes
            ],
        },
    )


def missing_note_input(summary: str) -> ServiceResult:
    return ServiceResult(
        summary=summary,
        data={"error": "missing_input"},
        status=ServiceResultStatus.MISSING_INPUT,
    )


def format_note_count(prefix: str, notes: list[NoteRecord]) -> str:
    if len(notes) == 1:
        return f"{prefix} 1 note."
    return f"{prefix} {len(notes)} notes."


def optional_string(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return text


def first_title(body: str) -> str:
    cleaned = " ".join(body.strip().split())
    if not cleaned:
        return "Untitled"
    return cleaned[:48]


def normalize_note_text(text: str) -> str:
    return " ".join(text.lower().strip().split())
