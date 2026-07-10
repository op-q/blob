from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from .services import (
    ActionParameter,
    ServiceAction,
    ServiceRequest,
    ServiceResult,
    ServiceResultStatus,
)


GOOGLE_CALENDAR_API_BASE_URL = "https://www.googleapis.com/calendar/v3"
DEFAULT_CALENDAR_ID = "primary"


@dataclass(frozen=True)
class CalendarEvent:
    id: str
    summary: str
    start: str = ""
    end: str = ""
    html_link: str = ""

    def as_dict(self) -> dict[str, str]:
        data = {
            "id": self.id,
            "summary": self.summary,
            "start": self.start,
            "end": self.end,
            "html_link": self.html_link,
        }
        return {key: value for key, value in data.items() if value}


class GoogleCalendarConnector:
    name = "calendar"
    actions = (
        ServiceAction(
            name="list_events",
            description="Read upcoming calendar events.",
            parameters=(
                ActionParameter(
                    "calendar_id",
                    "string",
                    False,
                    'Calendar id; defaults to "primary".',
                ),
                ActionParameter(
                    "max_results",
                    "integer",
                    False,
                    "Maximum events to return, from 1 to 50.",
                ),
            ),
        ),
        ServiceAction(
            name="create_event",
            description="Create a new calendar event.",
            requires_approval=True,
            parameters=(
                ActionParameter("summary", "string", True, "Event title."),
                ActionParameter("start", "string", True, "ISO date or date-time."),
                ActionParameter("end", "string", True, "ISO date or date-time."),
                ActionParameter("calendar_id", "string", False, "Target calendar id."),
                ActionParameter("location", "string", False, "Event location."),
                ActionParameter("description", "string", False, "Event description."),
                ActionParameter(
                    "time_zone",
                    "string",
                    False,
                    "IANA time zone for date-time values.",
                ),
            ),
        ),
        ServiceAction(
            name="update_event",
            description="Update an existing calendar event.",
            requires_approval=True,
            parameters=(
                ActionParameter("event_id", "string", True, "Event id to update."),
                ActionParameter("calendar_id", "string", False, "Target calendar id."),
                ActionParameter("summary", "string", False, "Replacement event title."),
                ActionParameter("start", "string", False, "Replacement ISO start."),
                ActionParameter("end", "string", False, "Replacement ISO end."),
                ActionParameter("location", "string", False, "Replacement location."),
                ActionParameter(
                    "description",
                    "string",
                    False,
                    "Replacement description.",
                ),
                ActionParameter(
                    "time_zone",
                    "string",
                    False,
                    "IANA time zone for date-time values.",
                ),
            ),
        ),
        ServiceAction(
            name="delete_event",
            description="Delete an existing calendar event.",
            requires_approval=True,
            parameters=(
                ActionParameter("event_id", "string", True, "Event id to delete."),
                ActionParameter("calendar_id", "string", False, "Target calendar id."),
            ),
        ),
    )

    def __init__(
        self,
        access_token: str | None = None,
        base_url: str = GOOGLE_CALENDAR_API_BASE_URL,
        timeout_seconds: float = 10.0,
        opener=urllib.request.urlopen,
    ) -> None:
        self.access_token = (
            access_token
            if access_token is not None
            else os.environ.get("GOOGLE_CALENDAR_ACCESS_TOKEN", "")
        ).strip()
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.opener = opener

    def run(self, request: ServiceRequest) -> ServiceResult:
        if request.action_name == "list_events":
            return self.list_events(request)

        if request.action_name == "create_event":
            return self.create_event(request)

        if request.action_name == "update_event":
            return self.update_event(request)

        if request.action_name == "delete_event":
            return self.delete_event(request)

        return ServiceResult(
            summary=f"calendar.{request.action_name} is not supported yet.",
            data={"error": "unsupported_action"},
            status=ServiceResultStatus.UNSUPPORTED_ACTION,
        )

    def list_events(self, request: ServiceRequest) -> ServiceResult:
        config_error = self.config_error()
        if config_error is not None:
            return config_error

        calendar_id = calendar_id_from(request)
        max_results = safe_int(request.parameters.get("max_results"), default=10, limit=50)
        query = urllib.parse.urlencode(
            {
                "singleEvents": "true",
                "orderBy": "startTime",
                "maxResults": str(max_results),
            }
        )
        return self.fetch_json(
            method="GET",
            path=f"/calendars/{quote_calendar_id(calendar_id)}/events?{query}",
            success_summary="calendar events listed.",
            parse_result=parse_list_events_result,
        )

    def create_event(self, request: ServiceRequest) -> ServiceResult:
        config_error = self.config_error()
        if config_error is not None:
            return config_error

        body = event_body_from(request)
        missing = missing_event_fields(body, required=("summary", "start", "end"))
        if missing:
            return missing_calendar_input(
                f"calendar.create_event needs {', '.join(missing)}."
            )

        calendar_id = calendar_id_from(request)
        return self.fetch_json(
            method="POST",
            path=f"/calendars/{quote_calendar_id(calendar_id)}/events",
            body=body,
            success_summary="calendar event created.",
            parse_result=parse_single_event_result,
        )

    def update_event(self, request: ServiceRequest) -> ServiceResult:
        config_error = self.config_error()
        if config_error is not None:
            return config_error

        event_id = text_param(request, "event_id")
        if not event_id:
            return missing_calendar_input("calendar.update_event needs event_id.")

        body = event_body_from(request)
        if not body:
            return missing_calendar_input("calendar.update_event needs changed fields.")

        calendar_id = calendar_id_from(request)
        return self.fetch_json(
            method="PATCH",
            path=(
                f"/calendars/{quote_calendar_id(calendar_id)}/events/"
                f"{urllib.parse.quote(event_id, safe='')}"
            ),
            body=body,
            success_summary="calendar event updated.",
            parse_result=parse_single_event_result,
        )

    def delete_event(self, request: ServiceRequest) -> ServiceResult:
        config_error = self.config_error()
        if config_error is not None:
            return config_error

        event_id = text_param(request, "event_id")
        if not event_id:
            return missing_calendar_input("calendar.delete_event needs event_id.")

        calendar_id = calendar_id_from(request)
        return self.fetch_json(
            method="DELETE",
            path=(
                f"/calendars/{quote_calendar_id(calendar_id)}/events/"
                f"{urllib.parse.quote(event_id, safe='')}"
            ),
            success_summary=f"calendar event {event_id} deleted.",
            parse_result=lambda payload: ServiceResult(
                summary=f"calendar event {event_id} deleted.",
                data={"event_id": event_id},
            ),
        )

    def config_error(self) -> ServiceResult | None:
        if self.access_token:
            return None

        return ServiceResult(
            summary=(
                "calendar is not configured. Connect Google Calendar OAuth before "
                "using calendar actions."
            ),
            data={"configured": False, "error": "missing_access_token"},
            status=ServiceResultStatus.NEEDS_CONFIG,
        )

    def fetch_json(
        self,
        *,
        method: str,
        path: str,
        success_summary: str,
        parse_result,
        body: dict[str, object] | None = None,
    ) -> ServiceResult:
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": "Blob/0.1",
            },
            method=method,
        )

        try:
            with self.opener(request, timeout=self.timeout_seconds) as response:
                status = int(getattr(response, "status", getattr(response, "code", 200)))
                raw_body = response.read()
        except urllib.error.HTTPError as error:
            return calendar_error_result(
                summary=f"calendar failed with HTTP {error.code}.",
                error="http_error",
                status=error.code,
                detail=read_error_body(error),
            )
        except urllib.error.URLError as error:
            return calendar_error_result(
                summary="calendar could not reach Google Calendar.",
                error="network_error",
                detail=str(error.reason),
            )
        except TimeoutError:
            return calendar_error_result(
                summary="calendar timed out.",
                error="timeout",
            )

        if status >= 400:
            return calendar_error_result(
                summary=f"calendar failed with HTTP {status}.",
                error="http_error",
                status=status,
            )

        if method == "DELETE" or not raw_body:
            return ServiceResult(summary=success_summary, data={})

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return calendar_error_result(
                summary="calendar returned unreadable data.",
                error="invalid_json",
            )

        if not isinstance(payload, dict):
            return calendar_error_result(
                summary="calendar returned an unexpected response.",
                error="invalid_response",
            )

        return parse_result(payload)


def calendar_id_from(request: ServiceRequest) -> str:
    return text_param(request, "calendar_id") or DEFAULT_CALENDAR_ID


def quote_calendar_id(calendar_id: str) -> str:
    return urllib.parse.quote(calendar_id, safe="")


def event_body_from(request: ServiceRequest) -> dict[str, object]:
    body: dict[str, object] = {}
    summary = text_param(request, "summary") or text_param(request, "title")
    location = text_param(request, "location")
    description = text_param(request, "description")
    start = text_param(request, "start")
    end = text_param(request, "end")
    time_zone = text_param(request, "time_zone")

    if summary:
        body["summary"] = summary
    if location:
        body["location"] = location
    if description:
        body["description"] = description
    if start:
        body["start"] = calendar_time(start, time_zone=time_zone)
    if end:
        body["end"] = calendar_time(end, time_zone=time_zone)
    return body


def calendar_time(value: str, *, time_zone: str = "") -> dict[str, str]:
    key = "date" if "T" not in value and len(value) == 10 else "dateTime"
    data = {key: value}
    if time_zone and key == "dateTime":
        data["timeZone"] = time_zone
    return data


def missing_event_fields(
    body: dict[str, object],
    *,
    required: tuple[str, ...],
) -> list[str]:
    return [field for field in required if field not in body]


def text_param(request: ServiceRequest, name: str) -> str:
    return " ".join(str(request.parameters.get(name) or "").strip().split())


def safe_int(value: object, *, default: int, limit: int) -> int:
    try:
        parsed = int(value or default)
    except (TypeError, ValueError):
        parsed = default
    return max(1, min(parsed, limit))


def parse_list_events_result(payload: dict[str, object]) -> ServiceResult:
    raw_items = payload.get("items")
    items = raw_items if isinstance(raw_items, list) else []
    events = [
        event
        for event in (event_from_payload(item) for item in items if isinstance(item, dict))
        if event is not None
    ]
    return ServiceResult(
        summary=(
            f"calendar returned {len(events)} event(s)."
            if events
            else "calendar returned no events."
        ),
        data={"events": [event.as_dict() for event in events]},
        status=ServiceResultStatus.SUCCESS if events else ServiceResultStatus.NO_RESULTS,
    )


def parse_single_event_result(payload: dict[str, object]) -> ServiceResult:
    event = event_from_payload(payload)
    if event is None:
        return calendar_error_result(
            summary="calendar returned an event without an id.",
            error="invalid_response",
        )

    return ServiceResult(
        summary=f'calendar event "{event.summary}" saved.',
        data={"event": event.as_dict()},
    )


def event_from_payload(payload: dict[str, object]) -> CalendarEvent | None:
    event_id = clean_text(payload.get("id"))
    if not event_id:
        return None
    return CalendarEvent(
        id=event_id,
        summary=clean_text(payload.get("summary")) or "(untitled)",
        start=event_time_text(payload.get("start")),
        end=event_time_text(payload.get("end")),
        html_link=clean_text(payload.get("htmlLink")),
    )


def event_time_text(value: object) -> str:
    if not isinstance(value, dict):
        return ""
    return clean_text(value.get("dateTime") or value.get("date"))


def clean_text(value: object) -> str:
    return str(value or "").strip()


def missing_calendar_input(summary: str) -> ServiceResult:
    return ServiceResult(
        summary=summary,
        data={"error": "missing_input"},
        status=ServiceResultStatus.MISSING_INPUT,
    )


def calendar_error_result(
    *,
    summary: str,
    error: str,
    status: int | None = None,
    detail: str = "",
) -> ServiceResult:
    data: dict[str, object] = {"configured": True, "error": error}
    if status is not None:
        data["status"] = status
    if detail:
        data["detail"] = detail
    return ServiceResult(
        summary=summary,
        data=data,
        status=ServiceResultStatus.FAILED,
    )


def read_error_body(error: urllib.error.HTTPError) -> str:
    try:
        return error.read().decode("utf-8", errors="replace")
    except Exception:
        return ""
