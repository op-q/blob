from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
import shlex
from urllib.parse import urlparse


class ConnectorAdmissionStatus(StrEnum):
    GREENLIT = "greenlit"
    NEEDS_MORE_INFO = "needs_more_info"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class ConnectorAdmissionRequest:
    name: str
    docs_url: str | None = None
    description: str = ""
    category: str = ""
    auth_method: str = ""
    scopes: tuple[str, ...] = ()
    actions: tuple[str, ...] = ()
    source_type: str = ""
    source_locator: str = ""
    transport: str = ""


@dataclass(frozen=True)
class ConnectorAdmissionDecision:
    status: ConnectorAdmissionStatus
    title: str
    reasons: tuple[str, ...] = ()
    requirements: tuple[str, ...] = ()
    allowed_autonomy: str = "Level 0: Discuss"
    action_notes: tuple[str, ...] = ()

    @property
    def is_greenlit(self) -> bool:
        return self.status == ConnectorAdmissionStatus.GREENLIT


BLOCKED_TERMS = {
    "ad spend",
    "ads",
    "asset trading",
    "bank",
    "banking",
    "billing",
    "checkout",
    "crypto",
    "exchange",
    "finance",
    "financial",
    "payroll",
    "procurement",
    "purchase",
    "refund",
    "stripe",
    "subscription",
    "trading",
    "wallet",
}

SENSITIVE_WRITE_TERMS = {
    "assign",
    "change permissions",
    "comment",
    "create",
    "delete",
    "deploy",
    "invite",
    "merge",
    "message",
    "overwrite",
    "post",
    "publish",
    "send",
    "write",
}

PLACEHOLDER_DOC_MARKERS = {
    "example.com",
    "localhost",
    "todo",
    "tbd",
    "fake",
    "test",
}


def evaluate_connector_candidate(
    request: ConnectorAdmissionRequest,
) -> ConnectorAdmissionDecision:
    name = request.name.strip()
    if not name:
        return ConnectorAdmissionDecision(
            status=ConnectorAdmissionStatus.NEEDS_MORE_INFO,
            title="Connector name missing",
            requirements=("Tell me the app or service name.",),
        )

    search_text = " ".join(
        [
            name,
            request.description,
            request.category,
            " ".join(request.actions),
            " ".join(request.scopes),
        ]
    ).lower()
    blocked_matches = sorted(term for term in BLOCKED_TERMS if term in search_text)
    if blocked_matches:
        return ConnectorAdmissionDecision(
            status=ConnectorAdmissionStatus.BLOCKED,
            title=f"{name} is blocked for now",
            reasons=(
                "It appears to touch money, billing, trading, purchasing, or another blocked category.",
                f"Matched blocked terms: {', '.join(blocked_matches)}.",
            ),
            requirements=(
                "Blob can discuss this area, but must not connect or act there until stronger policy exists.",
            ),
            allowed_autonomy="Level 5: Never For Now",
        )

    requirements: list[str] = []
    if not request.docs_url:
        requirements.append("Add a docs_url with official connection/API documentation.")
    else:
        requirements.extend(validate_docs_url(request.name, request.docs_url))
    if not request.auth_method:
        requirements.append("Declare the auth method, for example oauth, api_key, or manual.")
    if not request.actions:
        requirements.append("List the first read-only or draft actions Blob should support.")

    if requirements:
        return ConnectorAdmissionDecision(
            status=ConnectorAdmissionStatus.NEEDS_MORE_INFO,
            title=f"{name} needs more connector detail",
            requirements=tuple(requirements),
            allowed_autonomy="Level 0: Discuss",
        )

    action_notes = classify_action_notes(request.actions)
    allowed_autonomy = "Level 1: Read"
    if any("draft" in action.lower() for action in request.actions):
        allowed_autonomy = "Level 2: Draft"
    if action_notes:
        allowed_autonomy = "Level 3: Approved Write"

    return ConnectorAdmissionDecision(
        status=ConnectorAdmissionStatus.GREENLIT,
        title=f"{name} is greenlit for connector design",
        reasons=(
            "It has connection documentation.",
            "It is not in a blocked money or financial commitment category.",
            "The first version can stay scoped and visible.",
        ),
        requirements=(
            "Create a connector doc before real auth or execution.",
            "Start read-only where possible.",
            "Emit visible activity for every connector action.",
            "Require explicit approval for anything that sends, writes, deletes, publishes, invites, or represents the user.",
        ),
        allowed_autonomy=allowed_autonomy,
        action_notes=tuple(action_notes),
    )


def classify_action_notes(actions: tuple[str, ...]) -> list[str]:
    notes: list[str] = []
    for action in actions:
        normalized = action.lower().replace("_", " ")
        matched_terms = sorted(term for term in SENSITIVE_WRITE_TERMS if term in normalized)
        if matched_terms:
            notes.append(
                f"{action}: approval required before execution "
                f"({', '.join(matched_terms)})."
            )
    return notes


def validate_docs_url(service_name: str, docs_url: str) -> list[str]:
    parsed = urlparse(docs_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ["Use a real http(s) docs_url from the service or connector source."]

    normalized_url = docs_url.lower()
    host = parsed.netloc.lower()
    if any(marker in normalized_url for marker in PLACEHOLDER_DOC_MARKERS):
        return ["Replace placeholder/test docs_url with official connector documentation."]

    service_tokens = {
        token
        for token in service_name.lower().replace("_", " ").split()
        if len(token) >= 3
    }
    host_and_path = f"{host}{parsed.path}".lower()
    if (
        service_tokens
        and not any(token in host_and_path for token in service_tokens)
        and "mcp" not in host_and_path
        and "openapi" not in host_and_path
        and "discovery" not in host_and_path
    ):
        return [
            "Use docs that clearly match the requested service or a named MCP/OpenAPI source.",
        ]

    return []


def parse_connector_candidate(raw: str) -> ConnectorAdmissionRequest:
    parts = split_candidate_parts(raw)
    positional: list[str] = []
    fields: dict[str, str] = {}

    for part in parts:
        if "=" not in part:
            positional.append(part)
            continue

        key, value = part.split("=", maxsplit=1)
        fields[key.strip().lower()] = value.strip()

    name = fields.get("name") or " ".join(positional).strip()
    return ConnectorAdmissionRequest(
        name=name,
        docs_url=fields.get("docs") or fields.get("docs_url"),
        description=fields.get("description", ""),
        category=fields.get("category", ""),
        auth_method=fields.get("auth") or fields.get("auth_method") or "",
        scopes=split_csv_field(fields.get("scopes", "")),
        actions=split_csv_field(fields.get("actions", "")),
        source_type=fields.get("source") or fields.get("source_type") or "",
        source_locator=fields.get("locator") or fields.get("source_locator") or "",
        transport=fields.get("transport", ""),
    )


def parse_mcp_candidate(raw: str) -> ConnectorAdmissionRequest:
    candidate = parse_connector_candidate(raw)
    fields = parse_key_value_fields(raw)
    transport = fields.get("transport", candidate.transport).strip().lower()
    endpoint = fields.get("endpoint") or fields.get("url") or fields.get("mcp_url")
    command = fields.get("command") or fields.get("cmd")
    source_locator = (
        candidate.source_locator
        or endpoint
        or command
        or candidate.docs_url
        or ""
    )
    auth_method = candidate.auth_method
    if not auth_method and transport == "stdio":
        auth_method = "env"

    return ConnectorAdmissionRequest(
        name=candidate.name,
        docs_url=candidate.docs_url,
        description=candidate.description,
        category=candidate.category or "mcp",
        auth_method=auth_method,
        scopes=candidate.scopes,
        actions=candidate.actions,
        source_type="mcp",
        source_locator=source_locator,
        transport=transport,
    )


def mcp_candidate_from_fields(
    name: str,
    *,
    docs_url: str | None = None,
    description: str = "",
    transport: str = "",
    command: str | None = None,
    endpoint: str | None = None,
    actions: tuple[str, ...] = (),
) -> ConnectorAdmissionRequest:
    """Build an MCP admission candidate from structured client fields.

    Mirrors parse_mcp_candidate defaults so structured entry (mobile connector
    card) and raw text entry ('connect mcp ...') admit identically.
    """
    resolved_transport = transport.strip().lower()
    if not resolved_transport:
        if command:
            resolved_transport = "stdio"
        elif endpoint:
            resolved_transport = "http"
    source_locator = (endpoint or command or docs_url or "").strip()
    auth_method = "env" if resolved_transport == "stdio" else ""

    return ConnectorAdmissionRequest(
        name=name.strip(),
        docs_url=(docs_url or "").strip() or None,
        description=description.strip(),
        category="mcp",
        auth_method=auth_method,
        actions=actions,
        source_type="mcp",
        source_locator=source_locator,
        transport=resolved_transport,
    )


def parse_key_value_fields(raw: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for part in split_candidate_parts(raw):
        if "=" not in part:
            continue

        key, value = part.split("=", maxsplit=1)
        fields[key.strip().lower()] = value.strip()
    return fields


def split_candidate_parts(raw: str) -> list[str]:
    try:
        return shlex.split(raw)
    except ValueError:
        return raw.split()


def split_csv_field(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split(",") if part.strip())
