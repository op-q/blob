from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import os
import re
import sys
from typing import TYPE_CHECKING

from server.storage.repositories import (
    PendingDeliveryRecord,
    PendingDeliveryRepository,
    ScheduledItemRecord,
    ScheduledItemRepository,
)

from .schedule_intent import latest_occurrence_at_or_before, next_occurrence

if TYPE_CHECKING:
    from .runtime import AssistantRuntime
    from .session import AssistantResponse


DEFAULT_TICK_SECONDS = 30.0
DEFAULT_CATCHUP_MAX = timedelta(hours=6)
DEFAULT_RETRY_DELAY = timedelta(minutes=1)
DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_PROCESSING_LEASE = timedelta(minutes=5)
DEFAULT_DELIVERY_CLAIM_TIMEOUT = timedelta(minutes=5)


class UnsupportedScheduledAction(RuntimeError):
    pass


@dataclass(frozen=True)
class SchedulerSettings:
    tick_seconds: float = DEFAULT_TICK_SECONDS
    catchup_max: timedelta = DEFAULT_CATCHUP_MAX

    @classmethod
    def from_environment(cls) -> "SchedulerSettings":
        return cls(
            tick_seconds=parse_positive_seconds(
                os.environ.get("BLOB_SCHEDULER_TICK_SECONDS", ""),
                default=DEFAULT_TICK_SECONDS,
            ),
            catchup_max=parse_duration(
                os.environ.get("BLOB_SCHEDULER_CATCHUP_MAX", ""),
                default=DEFAULT_CATCHUP_MAX,
            ),
        )


@dataclass(frozen=True)
class SchedulerTickResult:
    claimed: int = 0
    prepared: int = 0
    missed: int = 0
    retried: int = 0
    failed: int = 0
    ready_user_ids: frozenset[str] = frozenset()


@dataclass(frozen=True)
class DeliveryEnvelope:
    delivery: PendingDeliveryRecord
    response: "AssistantResponse"


class DeliveryService:
    def __init__(
        self,
        pending_deliveries: PendingDeliveryRepository,
        runtime_for_user: Callable[[str | None], "AssistantRuntime"],
        *,
        clock: Callable[[], datetime] | None = None,
        claim_timeout: timedelta = DEFAULT_DELIVERY_CLAIM_TIMEOUT,
    ) -> None:
        self.pending_deliveries = pending_deliveries
        self.runtime_for_user = runtime_for_user
        self.clock = clock or (lambda: datetime.now(UTC))
        self.claim_timeout = claim_timeout

    def drain(self, user_id: str, *, limit: int = 20) -> list[DeliveryEnvelope]:
        moment = ensure_aware(self.clock())
        rows = self.pending_deliveries.claim_ready_for_user(
            user_id,
            claimed_at=moment,
            reclaim_before=moment - self.claim_timeout,
            limit=limit,
        )
        envelopes: list[DeliveryEnvelope] = []
        delivered_ids: list[str] = []
        runtime = self.runtime_for_user(user_id)
        for row in rows:
            try:
                response = runtime.respond_to_scheduled_delivery(
                    row,
                    delivered_at=moment,
                )
            except Exception as exc:  # pragma: no cover - defensive delivery boundary
                self.pending_deliveries.release_claim(row.id, error=str(exc))
                print(
                    f"[blob] scheduled delivery build failed: {exc!r}",
                    file=sys.stderr,
                    flush=True,
                )
                continue
            envelopes.append(DeliveryEnvelope(delivery=row, response=response))
            delivered_ids.append(row.id)
        self.pending_deliveries.mark_delivered(
            delivered_ids,
            delivered_at=moment,
        )
        return envelopes


class DeliveryNotifier:
    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[None]]] = {}

    def subscribe(self, user_id: str) -> asyncio.Queue[None]:
        queue: asyncio.Queue[None] = asyncio.Queue(maxsize=1)
        self._subscribers.setdefault(user_id, set()).add(queue)
        return queue

    def unsubscribe(self, user_id: str, queue: asyncio.Queue[None]) -> None:
        subscribers = self._subscribers.get(user_id)
        if subscribers is None:
            return
        subscribers.discard(queue)
        if not subscribers:
            self._subscribers.pop(user_id, None)

    async def publish(self, user_ids: frozenset[str]) -> None:
        for user_id in user_ids:
            for queue in tuple(self._subscribers.get(user_id, ())):
                if queue.full():
                    continue
                queue.put_nowait(None)


class Scheduler:
    def __init__(
        self,
        scheduled_items: ScheduledItemRepository,
        pending_deliveries: PendingDeliveryRepository,
        *,
        settings: SchedulerSettings | None = None,
        clock: Callable[[], datetime] | None = None,
        prepare_delivery: Callable[[PendingDeliveryRecord], dict[str, object]] | None = None,
        retry_delay: timedelta = DEFAULT_RETRY_DELAY,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        processing_lease: timedelta = DEFAULT_PROCESSING_LEASE,
        delivery_claim_timeout: timedelta = DEFAULT_DELIVERY_CLAIM_TIMEOUT,
    ) -> None:
        self.scheduled_items = scheduled_items
        self.pending_deliveries = pending_deliveries
        self.settings = settings or SchedulerSettings.from_environment()
        self.clock = clock or (lambda: datetime.now(UTC))
        self.prepare_delivery = prepare_delivery or prepare_speak_delivery
        self.retry_delay = retry_delay
        self.max_attempts = max(1, max_attempts)
        self.processing_lease = processing_lease
        self.delivery_claim_timeout = delivery_claim_timeout

    def tick(self, now: datetime | None = None) -> SchedulerTickResult:
        moment = ensure_aware(now or self.clock())
        claimed = 0
        missed_count = 0
        item_failures = 0
        for item in self.scheduled_items.due(moment):
            try:
                if item.next_fire_at is None:
                    continue
                first_due_at = parse_timestamp(item.next_fire_at)
                scheduled_for = latest_occurrence_at_or_before(
                    item.schedule,
                    item.timezone,
                    now=moment,
                    first_due_at=first_due_at,
                )
                next_fire_at = next_occurrence(
                    item.schedule,
                    item.timezone,
                    after=moment,
                )
                lateness = max(moment.astimezone(UTC) - scheduled_for, timedelta())
                missed = lateness >= self.settings.catchup_max
                payload = delivery_payload(
                    item,
                    scheduled_for=scheduled_for,
                    claimed_at=moment,
                    outcome="missed" if missed else "fired",
                )
                last_result = (
                    f"Missed {scheduled_for.isoformat()} by "
                    f"{int(lateness.total_seconds())} seconds; queued a truthful notice."
                    if missed
                    else f"Claimed {scheduled_for.isoformat()} for delivery."
                )
                delivery = self.scheduled_items.claim_fire(
                    item=item,
                    expected_next_fire_at=first_due_at,
                    scheduled_for=scheduled_for,
                    claimed_at=moment,
                    next_fire_at=next_fire_at,
                    payload=payload,
                    last_result=last_result,
                )
                if delivery is None:
                    continue
                claimed += 1
                missed_count += int(missed)
            except Exception as exc:  # keep one bad row from stopping every user
                item_failures += 1
                error = str(exc) or exc.__class__.__name__
                result = f"Paused after scheduler error: {error}"
                try:
                    self.scheduled_items.update_last_result(item.id, result)
                    self.scheduled_items.pause(user_id=item.user_id, item_id=item.id)
                except Exception as record_exc:  # pragma: no cover - storage failure
                    print(
                        f"[blob] could not record scheduler item failure: {record_exc!r}",
                        file=sys.stderr,
                        flush=True,
                    )
                print(
                    f"[blob] paused scheduled item {item.id}: {error}",
                    file=sys.stderr,
                    flush=True,
                )

        prepared, retried, failed = self._prepare_jobs(moment)
        return SchedulerTickResult(
            claimed=claimed,
            prepared=prepared,
            missed=missed_count,
            retried=retried,
            failed=failed + item_failures,
            ready_user_ids=frozenset(
                self.pending_deliveries.ready_user_ids(
                    reclaim_before=moment - self.delivery_claim_timeout,
                )
            ),
        )

    def _prepare_jobs(self, moment: datetime) -> tuple[int, int, int]:
        prepared = 0
        retried = 0
        failed = 0
        for delivery in self.pending_deliveries.claim_jobs(
            moment,
            lease_until=moment + self.processing_lease,
        ):
            try:
                if delivery.payload.get("outcome") == "missed":
                    payload = delivery.payload
                else:
                    payload = self.prepare_delivery(delivery)
            except UnsupportedScheduledAction as exc:
                failed += 1
                error = str(exc)
                payload = failure_delivery_payload(delivery, error)
                self.pending_deliveries.mark_failed(
                    delivery.id,
                    payload=payload,
                    error=error,
                )
                self.scheduled_items.update_last_result(
                    delivery.scheduled_item_id,
                    f"Scheduled action refused: {error}",
                )
                continue
            except Exception as exc:
                error = str(exc) or exc.__class__.__name__
                if delivery.attempts < self.max_attempts:
                    retried += 1
                    self.pending_deliveries.mark_retry(
                        delivery.id,
                        run_after=moment + self.retry_delay,
                        error=error,
                    )
                    self.scheduled_items.update_last_result(
                        delivery.scheduled_item_id,
                        f"Delivery preparation attempt {delivery.attempts} failed: {error}",
                    )
                    continue
                failed += 1
                payload = failure_delivery_payload(delivery, error)
                self.pending_deliveries.mark_failed(
                    delivery.id,
                    payload=payload,
                    error=error,
                )
                self.scheduled_items.update_last_result(
                    delivery.scheduled_item_id,
                    f"Delivery preparation failed after {delivery.attempts} attempts: {error}",
                )
                continue

            prepared += 1
            self.pending_deliveries.mark_ready(delivery.id, payload=payload)
            if payload.get("outcome") == "missed":
                last_result = (
                    f"Missed {delivery.scheduled_for}; truthful notice waiting."
                )
            else:
                last_result = f"Delivery waiting for {delivery.scheduled_for}."
            self.scheduled_items.update_last_result(
                delivery.scheduled_item_id,
                last_result,
            )
        return prepared, retried, failed


async def run_scheduler_loop(
    scheduler: Scheduler,
    stop_event: asyncio.Event,
    *,
    on_ready: Callable[[frozenset[str]], Awaitable[None]] | None = None,
) -> None:
    while not stop_event.is_set():
        try:
            result = await asyncio.to_thread(scheduler.tick)
            if on_ready is not None and result.ready_user_ids:
                await on_ready(result.ready_user_ids)
        except Exception as exc:  # pragma: no cover - defensive process boundary
            print(f"[blob] scheduler tick failed: {exc!r}", file=sys.stderr, flush=True)
        try:
            await asyncio.wait_for(
                stop_event.wait(),
                timeout=scheduler.settings.tick_seconds,
            )
        except TimeoutError:
            continue


def prepare_speak_delivery(delivery: PendingDeliveryRecord) -> dict[str, object]:
    action = delivery.payload.get("action")
    action_type = str(action.get("type") if isinstance(action, dict) else "")
    if action_type != "speak":
        raise UnsupportedScheduledAction(
            "scheduled connector actions are not enabled in v1; nothing ran"
        )
    text = str(action.get("text") or "").strip()
    if not text:
        raise UnsupportedScheduledAction("the scheduled reminder has no speech payload")
    return delivery.payload


def prepare_runtime_delivery(
    delivery: PendingDeliveryRecord,
    runtime_for_user: Callable[[str | None], "AssistantRuntime"],
) -> dict[str, object]:
    action = delivery.payload.get("action")
    action_type = str(action.get("type") if isinstance(action, dict) else "")
    if action_type == "speak":
        return prepare_speak_delivery(delivery)
    if action_type not in {"briefing", "task_due", "banked_tasks"}:
        raise UnsupportedScheduledAction(
            "scheduled connector actions are not enabled in v1; nothing ran"
        )

    runtime = runtime_for_user(delivery.user_id)
    banked_task_ids: list[str] | None = None
    if action_type == "briefing":
        raw_project_id = delivery.payload.get("project_id")
        project_id = str(raw_project_id) if raw_project_id else None
        response = runtime.build_briefing_response(
            project_id=project_id,
            use_current_project=False,
        )
    elif action_type == "task_due":
        task_id = str(action.get("task_id") or "").strip() if isinstance(action, dict) else ""
        if not task_id:
            raise UnsupportedScheduledAction(
                "the scheduled task has no queue row; nothing ran"
            )
        response = runtime.build_task_due_response(task_id)
    else:
        tasks = runtime.banked_tasks()
        response = runtime.build_banked_tasks_response(
            tasks=tasks,
            scheduled=True,
            remember=False,
        )
        banked_task_ids = [task.id for task in tasks]
    prepared_response: dict[str, object] = {
        "face_state": response.face_state.value,
        "caption": response.caption,
        "speech": response.speech,
    }
    if response.content is not None:
        prepared_response["content"] = response.content
    if response.blocks is not None:
        prepared_response["blocks"] = list(response.blocks)
    if response.current_project is not None:
        prepared_response["current_project"] = response.current_project
    prepared_payload = {**delivery.payload, "prepared_response": prepared_response}
    if banked_task_ids is not None:
        prepared_payload["banked_task_ids"] = banked_task_ids
    return prepared_payload


def delivery_payload(
    item: ScheduledItemRecord,
    *,
    scheduled_for: datetime,
    claimed_at: datetime,
    outcome: str,
) -> dict[str, object]:
    return {
        "action": item.action,
        "claimed_at": claimed_at.astimezone(UTC).isoformat(),
        "outcome": outcome,
        "project_id": item.project_id,
        "scheduled_for": scheduled_for.astimezone(UTC).isoformat(),
        "spec_text": item.spec_text,
        "timezone": item.timezone,
    }


def failure_delivery_payload(
    delivery: PendingDeliveryRecord,
    error: str,
) -> dict[str, object]:
    return {
        **delivery.payload,
        "error": error,
        "outcome": "failed",
    }


def parse_positive_seconds(value: str, *, default: float) -> float:
    try:
        parsed = float(value.strip())
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


def parse_duration(value: str, *, default: timedelta) -> timedelta:
    normalized = value.strip().lower()
    if not normalized:
        return default
    match = re.fullmatch(r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>[smh]?)", normalized)
    if match is None:
        return default
    amount = float(match.group("value"))
    if amount <= 0:
        return default
    multiplier = {"": 1, "s": 1, "m": 60, "h": 3600}[match.group("unit")]
    return timedelta(seconds=amount * multiplier)


def parse_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return ensure_aware(parsed).astimezone(UTC)


def ensure_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("Scheduler clocks must include a timezone.")
    return value
