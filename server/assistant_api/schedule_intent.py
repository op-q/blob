from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from pathlib import Path
import os
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from server.storage.repositories import ScheduledItemRecord


WEEKDAYS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)
TIME_PATTERN = re.compile(
    r"\bat\s+(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*"
    r"(?P<meridiem>a\.?m\.?|p\.?m\.?)?\b",
    re.IGNORECASE,
)
RELATIVE_PATTERN = re.compile(
    r"\bin\s+(?P<count>\d+)\s+(?P<unit>minutes?|hours?)\b",
    re.IGNORECASE,
)
ISO_DATE_PATTERN = re.compile(r"\b(?P<date>\d{4}-\d{2}-\d{2})\b")
CANCEL_TIME_PATTERN = re.compile(
    r"\b(?:"
    r"(?:[01]?\d|2[0-3]):[0-5]\d|"
    r"(?:0?[1-9]|1[0-2])(?::[0-5]\d)?\s*(?:a\.?m\.?|p\.?m\.?)"
    r")\b",
    re.IGNORECASE,
)
WEEKDAY_PATTERN = "|".join(WEEKDAYS)


class ScheduleParseError(ValueError):
    pass


@dataclass(frozen=True)
class ScheduleDraft:
    kind: str
    spec_text: str
    schedule: dict[str, object]
    timezone: str
    next_fire_at: datetime
    action_text: str
    action_type: str = ""
    task_id: str | None = None
    project_id: str | None = None


def is_schedule_capture_request(text: str) -> bool:
    command = normalize(text)
    if not command or is_explicit_memory_command(command):
        return False
    if "how did you create" in command or "did not create a scheduled" in command:
        return False
    if "remind me" in command or command.startswith("reminder "):
        return True
    if command.startswith("remember ") and has_time_language(command):
        return True
    if re.search(
        r"\b(?:set|create|make|schedule|setup|set up)\b.*\breminder\b",
        command,
    ):
        return True
    if has_time_language(command) and re.search(
        r"\b(?:set|create|make|schedule|setup|set up)\b.*"
        r"\b(?:routine|scheduled task|scheduled job)\b",
        command,
    ):
        return True
    return bool(
        re.match(r"^every\s+", command)
        and (TIME_PATTERN.search(command) or "morning" in command)
    )


def is_banked_tasks_ping_request(text: str) -> bool:
    command = normalize(text)
    return bool(
        re.match(
            r"^(?:please\s+)?ping\s+me\s+when\s+(?:my\s+)?tokens?\s+"
            r"(?:are\s+)?back\b",
            command,
        )
    )


def banked_tasks_schedule_capture_text(text: str) -> str:
    normalized = re.sub(
        r"^(?:please\s+)?ping\s+me\s+when\s+(?:my\s+)?tokens?\s+"
        r"(?:are\s+)?back\b",
        "remind me to check banked tasks",
        text.strip(),
        count=1,
        flags=re.IGNORECASE,
    )
    return re.sub(
        r"\baround\s+(?=\d{1,2}(?::\d{2})?(?:\s*(?:a\.?m\.?|p\.?m\.?))?\b)",
        "at ",
        normalized,
        count=1,
        flags=re.IGNORECASE,
    )


def is_schedule_list_request(text: str) -> bool:
    command = normalize(text).rstrip("?.!")
    return command in {
        "what is scheduled",
        "what's scheduled",
        "show my schedule",
        "show my reminders",
        "list my reminders",
        "list reminders",
        "what reminders do i have",
        "what routines do i have",
    }


def is_schedule_cancel_request(text: str) -> bool:
    command = normalize(text)
    return command.startswith(("cancel ", "delete ", "remove ", "stop ")) and bool(
        re.search(r"\b(?:reminders?|routines?|scheduled|schedule)\b", command)
        or CANCEL_TIME_PATTERN.search(command)
    )


def schedule_capture_interrupted(text: str) -> bool:
    command = normalize(text)
    return command.endswith("?") or command.startswith(
        ("what ", "why ", "when ", "where ", "who ", "how ", "can ", "could ")
    )


def is_schedule_confirmation(text: str) -> bool:
    return normalize(text).strip(".! ") in {
        "yes",
        "yep",
        "yeah",
        "sure",
        "confirm",
        "confirmed",
        "lock it in",
        "do it",
        "please do",
    }


def is_schedule_rejection(text: str) -> bool:
    return normalize(text).strip(".! ") in {
        "no",
        "nope",
        "cancel",
        "never mind",
        "nevermind",
        "stop",
    }


def parse_schedule_draft(
    text: str,
    *,
    now: datetime,
    timezone_name: str,
) -> ScheduleDraft:
    if now.tzinfo is None:
        raise ValueError("Schedule parsing needs an aware clock.")
    timezone = timezone_for(timezone_name)
    local_now = now.astimezone(timezone)
    command = normalize(text)
    schedule = parse_schedule(command, local_now)
    next_fire_at = next_occurrence(schedule, timezone_name, after=now)
    if next_fire_at is None:
        raise ScheduleParseError("Give me a concrete future time and I can hold it.")

    action_text = extract_action_text(text, schedule)
    if not action_text:
        raise ScheduleParseError("Tell me what the reminder should say, too.")

    return ScheduleDraft(
        kind="routine" if schedule["kind"] != "at" else "reminder",
        spec_text=text.strip(),
        schedule=schedule,
        timezone=timezone_name,
        next_fire_at=next_fire_at,
        action_text=action_text,
    )


def parse_schedule(command: str, local_now: datetime) -> dict[str, object]:
    time_match = TIME_PATTERN.search(command)
    recurrence_kind, weekly_day = recurrence_from(command)
    if recurrence_kind is not None:
        if time_match is None:
            raise ScheduleParseError(
                "Give me a concrete clock time. I do not pick a default morning for you."
            )
        clock_time = time_from_match(time_match)
        schedule: dict[str, object] = {
            "kind": recurrence_kind,
            "time": clock_time.strftime("%H:%M"),
        }
        if weekly_day is not None:
            schedule["weekday"] = weekly_day
        return schedule

    relative_match = RELATIVE_PATTERN.search(command)
    if relative_match is not None:
        count = int(relative_match.group("count"))
        if count <= 0:
            raise ScheduleParseError("Give me a future time, not zero minutes from now.")
        unit = relative_match.group("unit").lower()
        delta = timedelta(hours=count) if unit.startswith("hour") else timedelta(minutes=count)
        resolved = (local_now + delta).replace(second=0, microsecond=0)
        return {"kind": "at", "at": resolved.isoformat()}

    if time_match is None:
        raise ScheduleParseError(
            "Give me a concrete time, like tomorrow at 9 or every weekday at 8:30."
        )

    clock_time = time_from_match(time_match)
    target_date = one_shot_date(command, local_now.date())
    resolved = valid_local_datetime(target_date, clock_time, local_now.tzinfo)
    has_explicit_date = bool(
        "today" in command
        or "tomorrow" in command
        or ISO_DATE_PATTERN.search(command)
        or re.search(rf"\bnext\s+(?:{WEEKDAY_PATTERN})\b", command)
    )
    if resolved <= local_now:
        if has_explicit_date:
            raise ScheduleParseError("That resolved time has already passed. Give me a future one.")
        resolved = valid_local_datetime(
            target_date + timedelta(days=1),
            clock_time,
            local_now.tzinfo,
        )
    return {"kind": "at", "at": resolved.isoformat()}


def recurrence_from(command: str) -> tuple[str | None, str | None]:
    if re.search(r"\bevery\s+weekdays?\b|\bweekdays\b", command):
        return "weekdays", None
    if re.search(r"\bevery\s+day\b|\bdaily\b", command):
        return "daily", None
    weekday_match = re.search(rf"\bevery\s+({WEEKDAY_PATTERN})\b", command)
    if weekday_match is not None:
        return "weekly", weekday_match.group(1)
    if "weekly" in command:
        weekday_match = re.search(rf"\bon\s+({WEEKDAY_PATTERN})\b", command)
        if weekday_match is None:
            raise ScheduleParseError("Tell me which weekday the weekly routine belongs to.")
        return "weekly", weekday_match.group(1)
    if "every morning" in command or "each morning" in command:
        return "daily", None
    return None, None


def next_occurrence(
    schedule: dict[str, object],
    timezone_name: str,
    *,
    after: datetime,
) -> datetime | None:
    if after.tzinfo is None:
        raise ValueError("Occurrence calculation needs an aware clock.")
    timezone = timezone_for(timezone_name)
    kind = str(schedule.get("kind") or "")
    if kind == "at":
        value = str(schedule.get("at") or "")
        try:
            occurrence = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ScheduleParseError("The one-shot schedule has an invalid timestamp.") from exc
        if occurrence.tzinfo is None:
            raise ScheduleParseError("The one-shot schedule is missing a timezone.")
        occurrence = occurrence.astimezone(UTC)
        return occurrence if occurrence > after.astimezone(UTC) else None

    clock_time = schedule_clock_time(schedule)
    local_after = after.astimezone(timezone)
    for day_offset in range(0, 15):
        candidate_date = local_after.date() + timedelta(days=day_offset)
        if not recurrence_matches_date(schedule, candidate_date):
            continue
        try:
            candidate = valid_local_datetime(candidate_date, clock_time, timezone)
        except ScheduleParseError:
            # A recurring wall time simply has no occurrence on a DST-gap day.
            continue
        if candidate > local_after:
            return candidate.astimezone(UTC)
    return None


def latest_occurrence_at_or_before(
    schedule: dict[str, object],
    timezone_name: str,
    *,
    now: datetime,
    first_due_at: datetime,
) -> datetime:
    if now.tzinfo is None or first_due_at.tzinfo is None:
        raise ValueError("Occurrence calculation needs aware timestamps.")
    if str(schedule.get("kind") or "") == "at":
        return first_due_at.astimezone(UTC)

    timezone = timezone_for(timezone_name)
    local_now = now.astimezone(timezone)
    clock_time = schedule_clock_time(schedule)
    for day_offset in range(0, 15):
        candidate_date = local_now.date() - timedelta(days=day_offset)
        if not recurrence_matches_date(schedule, candidate_date):
            continue
        try:
            candidate = valid_local_datetime(candidate_date, clock_time, timezone)
        except ScheduleParseError:
            # Search earlier valid recurrence days instead of poisoning the tick.
            continue
        if candidate <= local_now and candidate.astimezone(UTC) >= first_due_at.astimezone(UTC):
            return candidate.astimezone(UTC)
    return first_due_at.astimezone(UTC)


def recurrence_matches_date(schedule: dict[str, object], candidate: date) -> bool:
    kind = str(schedule.get("kind") or "")
    if kind == "daily":
        return True
    if kind == "weekdays":
        return candidate.weekday() < 5
    if kind == "weekly":
        weekday = str(schedule.get("weekday") or "")
        return weekday in WEEKDAYS and candidate.weekday() == WEEKDAYS.index(weekday)
    return False


def format_schedule_confirmation(draft: ScheduleDraft) -> str:
    resolved = format_absolute_time(draft.next_fire_at, draft.timezone)
    recurrence = format_recurrence(draft.schedule)
    item_label = (
        "Task due"
        if draft.task_id
        else "Banked tasks ping"
        if draft.action_type == "banked_tasks"
        else "Reminder"
    )
    if recurrence:
        return (
            f"{recurrence}. Next one: {resolved}. {item_label}: {draft.action_text!r}. "
            "Lock it in?"
        )
    return f"{resolved}. {item_label}: {draft.action_text!r}. Lock it in?"


def format_scheduled_item(item: ScheduledItemRecord) -> str:
    next_fire = "no next fire"
    if item.next_fire_at:
        next_fire = format_absolute_time(
            datetime.fromisoformat(item.next_fire_at.replace("Z", "+00:00")),
            item.timezone,
        )
    action_text = str(item.action.get("text") or item.spec_text)
    recurrence = format_recurrence(item.schedule)
    schedule_label = recurrence or next_fire
    if recurrence:
        schedule_label = f"{recurrence}; next {next_fire}"
    return f"{action_text} — {schedule_label} [{item.status}]"


def format_absolute_time(moment: datetime, timezone_name: str) -> str:
    local = moment.astimezone(timezone_for(timezone_name))
    hour = local.strftime("%I").lstrip("0") or "0"
    offset = local.strftime("%z")
    offset_label = f"UTC{offset[:3]}:{offset[3:]}" if offset else "UTC"
    return (
        f"{local.strftime('%A, %B')} {local.day}, {local.year} at "
        f"{hour}:{local.strftime('%M %p')} {timezone_name} ({offset_label})"
    )


def format_recurrence(schedule: dict[str, object]) -> str:
    kind = str(schedule.get("kind") or "")
    value = str(schedule.get("time") or "")
    if kind not in {"daily", "weekdays", "weekly"} or not value:
        return ""
    hour, minute = (int(part) for part in value.split(":"))
    label = format_clock(time(hour, minute))
    if kind == "daily":
        return f"Every day at {label}"
    if kind == "weekdays":
        return f"Every weekday at {label}"
    weekday = str(schedule.get("weekday") or "").capitalize()
    return f"Every {weekday} at {label}"


def server_local_timezone_name() -> str:
    configured = os.environ.get("TZ", "").strip()
    if configured:
        try:
            ZoneInfo(configured)
        except ZoneInfoNotFoundError:
            pass
        else:
            return configured

    try:
        resolved = str(Path("/etc/localtime").resolve())
    except OSError:
        resolved = ""
    marker = "/zoneinfo/"
    if marker in resolved:
        candidate = resolved.split(marker, 1)[1]
        try:
            ZoneInfo(candidate)
        except ZoneInfoNotFoundError:
            pass
        else:
            return candidate

    local = datetime.now().astimezone()
    key = getattr(local.tzinfo, "key", None)
    return str(key or "UTC")


def timezone_for(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError as exc:
        raise ScheduleParseError(f'Timezone "{name}" is not available.') from exc


def has_time_language(command: str) -> bool:
    return bool(
        TIME_PATTERN.search(command)
        or RELATIVE_PATTERN.search(command)
        or any(marker in command for marker in ("today", "tomorrow", "daily", "weekday"))
    )


def is_explicit_memory_command(command: str) -> bool:
    return bool(re.match(r"^remember\s+(?:preference|note|routine|profile)\s*:", command))


def one_shot_date(command: str, today: date) -> date:
    if "tomorrow" in command:
        return today + timedelta(days=1)
    if "today" in command:
        return today
    date_match = ISO_DATE_PATTERN.search(command)
    if date_match is not None:
        try:
            return date.fromisoformat(date_match.group("date"))
        except ValueError as exc:
            raise ScheduleParseError("That calendar date is not valid.") from exc
    weekday_match = re.search(rf"\bnext\s+({WEEKDAY_PATTERN})\b", command)
    if weekday_match is not None:
        target_weekday = WEEKDAYS.index(weekday_match.group(1))
        days_ahead = (target_weekday - today.weekday()) % 7
        return today + timedelta(days=days_ahead or 7)
    return today


def time_from_match(match: re.Match[str]) -> time:
    hour = int(match.group("hour"))
    minute = int(match.group("minute") or 0)
    meridiem = (match.group("meridiem") or "").lower().replace(".", "")
    if minute > 59:
        raise ScheduleParseError("That minute value is not a clock time.")
    if meridiem:
        if not 1 <= hour <= 12:
            raise ScheduleParseError("Use an hour from 1 to 12 with am or pm.")
        if meridiem == "pm" and hour != 12:
            hour += 12
        if meridiem == "am" and hour == 12:
            hour = 0
    elif not 0 <= hour <= 23:
        raise ScheduleParseError("Use a clock hour from 0 to 23.")
    return time(hour, minute)


def schedule_clock_time(schedule: dict[str, object]) -> time:
    value = str(schedule.get("time") or "")
    try:
        hour, minute = (int(part) for part in value.split(":"))
        return time(hour, minute)
    except (TypeError, ValueError) as exc:
        raise ScheduleParseError("The recurrence is missing a valid clock time.") from exc


def valid_local_datetime(target_date: date, clock_time: time, timezone: tzinfo) -> datetime:
    candidate = datetime.combine(target_date, clock_time, tzinfo=timezone)
    round_trip = candidate.astimezone(UTC).astimezone(timezone)
    if round_trip.replace(fold=candidate.fold) != candidate:
        raise ScheduleParseError("That local time does not exist because the clock changes then.")
    return candidate


def extract_action_text(text: str, schedule: dict[str, object]) -> str:
    cleaned = text.strip().strip(". ")
    if schedule.get("kind") != "at" and "," in cleaned:
        cleaned = cleaned.split(",", 1)[1]
    cleaned = re.sub(
        r"^(?:please\s+)?(?:remind\s+me(?:\s+to)?|remember|"
        r"set\s+(?:up\s+)?a\s+reminder(?:\s+for)?|"
        r"create\s+a\s+reminder(?:\s+for)?|schedule\s+a\s+reminder(?:\s+for)?)\s+",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = RELATIVE_PATTERN.sub("", cleaned)
    cleaned = TIME_PATTERN.sub("", cleaned)
    cleaned = ISO_DATE_PATTERN.sub("", cleaned)
    cleaned = re.sub(
        r"\b(?:today|tomorrow|next\s+(?:" + WEEKDAY_PATTERN + r"))\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"^\s*(?:every\s+(?:day|weekday|weekdays|" + WEEKDAY_PATTERN + r")|daily|weekly)\s*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"^\s*(?:for\s+)?to\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.-")
    return cleaned


def format_clock(value: time) -> str:
    hour = value.strftime("%I").lstrip("0") or "0"
    return f"{hour}:{value.strftime('%M %p')}"


def normalize(text: str) -> str:
    return " ".join(text.lower().strip().split())
