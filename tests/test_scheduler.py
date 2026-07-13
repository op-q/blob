import sqlite3
import asyncio
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from server.assistant_api.runtime import AssistantRuntime
from server.assistant_api.app import create_app
from server.assistant_api.scheduler import (
    DeliveryNotifier,
    DeliveryService,
    Scheduler,
    SchedulerSettings,
    prepare_runtime_delivery,
)
from server.assistant_api.session import AssistantResponse, FaceState
from server.storage import (
    PendingDeliveryRepository,
    ScheduledItemRepository,
    UserRecord,
    UserRepository,
    initialize_database,
)


NOW = datetime(2026, 7, 13, 9, 0, tzinfo=UTC)


class SchedulerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.connection = sqlite3.connect(":memory:", check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(self.connection)
        UserRepository(self.connection).upsert(UserRecord(id="user-1", display_name="O"))
        self.items = ScheduledItemRepository(self.connection)
        self.deliveries = PendingDeliveryRepository(
            self.connection,
            lock=self.items.lock,
        )
        self.settings = SchedulerSettings(
            tick_seconds=30,
            catchup_max=timedelta(hours=6),
        )

    def tearDown(self) -> None:
        self.connection.close()

    def create_item(
        self,
        *,
        schedule: dict[str, object],
        next_fire_at: datetime,
        action: dict[str, object] | None = None,
    ):
        return self.items.create(
            user_id="user-1",
            kind="reminder" if schedule["kind"] == "at" else "routine",
            spec_text="A scheduled test reminder.",
            schedule=schedule,
            timezone="Europe/Stockholm",
            next_fire_at=next_fire_at,
            action=action or {"type": "speak", "text": "Test reminder."},
        )

    def test_on_time_one_shot_fires_and_completes(self) -> None:
        item = self.create_item(
            schedule={"kind": "at", "at": NOW.isoformat()},
            next_fire_at=NOW,
        )
        scheduler = Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: NOW,
        )

        result = scheduler.tick()

        stored = self.items.get(item.id)
        delivery = self.deliveries.list_for_item(item.id)[0]
        self.assertEqual(result.claimed, 1)
        self.assertEqual(result.prepared, 1)
        self.assertEqual(stored.status, "done")
        self.assertEqual(delivery.status, "waiting")
        self.assertEqual(delivery.attempts, 1)
        self.assertEqual(delivery.payload["outcome"], "fired")

    def test_recurrence_fires_only_latest_missed_occurrence_and_advances(self) -> None:
        first_due = datetime(2026, 7, 10, 6, 0, tzinfo=UTC)
        item = self.create_item(
            schedule={"kind": "daily", "time": "08:00"},
            next_fire_at=first_due,
        )
        scheduler = Scheduler(
            self.items,
            self.deliveries,
            settings=SchedulerSettings(
                tick_seconds=30,
                catchup_max=timedelta(days=10),
            ),
            clock=lambda: NOW,
        )

        result = scheduler.tick()

        delivery = self.deliveries.list_for_item(item.id)[0]
        stored = self.items.get(item.id)
        self.assertEqual(result.claimed, 1)
        self.assertEqual(len(self.deliveries.list_for_item(item.id)), 1)
        self.assertEqual(
            delivery.scheduled_for,
            datetime(2026, 7, 13, 6, 0, tzinfo=UTC).isoformat(),
        )
        self.assertEqual(
            stored.next_fire_at,
            datetime(2026, 7, 14, 6, 0, tzinfo=UTC).isoformat(),
        )

    def test_dst_gap_skips_missing_day_processes_others_and_resumes(self) -> None:
        gap_item = self.create_item(
            schedule={"kind": "daily", "time": "02:30"},
            next_fire_at=datetime(2027, 3, 27, 1, 30, tzinfo=UTC),
        )
        other_item = self.create_item(
            schedule={"kind": "at", "at": "2027-03-28T01:40:00+00:00"},
            next_fire_at=datetime(2027, 3, 28, 1, 40, tzinfo=UTC),
        )
        clock = {"now": datetime(2027, 3, 28, 1, 45, tzinfo=UTC)}
        scheduler = Scheduler(
            self.items,
            self.deliveries,
            settings=SchedulerSettings(
                tick_seconds=30,
                catchup_max=timedelta(days=2),
            ),
            clock=lambda: clock["now"],
        )

        gap_day = scheduler.tick()

        self.assertEqual(gap_day.claimed, 2)
        self.assertEqual(len(self.deliveries.list_for_item(other_item.id)), 1)
        self.assertEqual(
            self.items.get(gap_item.id).next_fire_at,
            datetime(2027, 3, 29, 0, 30, tzinfo=UTC).isoformat(),
        )

        clock["now"] = datetime(2027, 3, 29, 0, 31, tzinfo=UTC)
        resumed = scheduler.tick()

        self.assertEqual(resumed.claimed, 1)
        self.assertEqual(len(self.deliveries.list_for_item(gap_item.id)), 2)
        self.assertEqual(self.items.get(gap_item.id).status, "active")

    def test_poisoned_item_is_paused_without_aborting_tick(self) -> None:
        poisoned = self.items.create(
            user_id="user-1",
            kind="routine",
            spec_text="Bad timezone test.",
            schedule={"kind": "daily", "time": "08:00"},
            timezone="Mars/Olympus",
            next_fire_at=NOW,
            action={"type": "speak", "text": "Never runs."},
        )
        healthy = self.create_item(
            schedule={"kind": "at", "at": NOW.isoformat()},
            next_fire_at=NOW,
        )

        result = Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: NOW,
        ).tick()

        stored = self.items.get(poisoned.id)
        self.assertEqual(result.claimed, 1)
        self.assertEqual(result.failed, 1)
        self.assertEqual(stored.status, "paused")
        self.assertIn("Mars/Olympus", stored.last_result)
        self.assertEqual(len(self.deliveries.list_for_item(healthy.id)), 1)

    def test_catchup_inside_window_fires_and_outside_window_marks_missed(self) -> None:
        inside_due = NOW - timedelta(hours=2)
        outside_due = NOW - timedelta(hours=7)
        inside = self.create_item(
            schedule={"kind": "at", "at": inside_due.isoformat()},
            next_fire_at=inside_due,
        )
        outside = self.create_item(
            schedule={"kind": "at", "at": outside_due.isoformat()},
            next_fire_at=outside_due,
        )
        scheduler = Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: NOW,
        )

        result = scheduler.tick()

        self.assertEqual(result.claimed, 2)
        self.assertEqual(result.missed, 1)
        self.assertEqual(
            self.deliveries.list_for_item(inside.id)[0].payload["outcome"],
            "fired",
        )
        self.assertEqual(
            self.deliveries.list_for_item(outside.id)[0].payload["outcome"],
            "missed",
        )
        self.assertIn("Missed", self.items.get(outside.id).last_result)

    def test_two_ticks_claim_one_fire_once(self) -> None:
        item = self.create_item(
            schedule={"kind": "at", "at": NOW.isoformat()},
            next_fire_at=NOW,
        )
        first = Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: NOW,
        )
        second = Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: NOW,
        )

        first_result = first.tick()
        second_result = second.tick()

        self.assertEqual(first_result.claimed + second_result.claimed, 1)
        self.assertEqual(len(self.deliveries.list_for_item(item.id)), 1)

    def test_failed_preparation_retries_with_fake_clock_and_no_sleep(self) -> None:
        item = self.create_item(
            schedule={"kind": "at", "at": NOW.isoformat()},
            next_fire_at=NOW,
        )
        clock = {"now": NOW}

        def fail_prepare(_delivery):  # type: ignore[no-untyped-def]
            raise RuntimeError("temporary bruise")

        scheduler = Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: clock["now"],
            prepare_delivery=fail_prepare,
            retry_delay=timedelta(minutes=1),
            max_attempts=3,
        )

        first = scheduler.tick()
        clock["now"] += timedelta(minutes=1)
        second = scheduler.tick()
        clock["now"] += timedelta(minutes=1)
        third = scheduler.tick()

        delivery = self.deliveries.list_for_item(item.id)[0]
        self.assertEqual((first.retried, second.retried, third.failed), (1, 1, 1))
        self.assertEqual(delivery.status, "failed")
        self.assertEqual(delivery.attempts, 3)
        self.assertIn("temporary bruise", delivery.last_error)
        self.assertIn("user-1", third.ready_user_ids)

    def test_interrupted_processing_job_is_reclaimed_after_lease(self) -> None:
        item = self.create_item(
            schedule={"kind": "at", "at": NOW.isoformat()},
            next_fire_at=NOW,
        )
        scheduler = Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: NOW,
        )
        scheduler.tick()
        delivery = self.deliveries.list_for_item(item.id)[0]
        self.connection.execute(
            """
            UPDATE pending_deliveries
            SET status = 'processing', run_after = ?
            WHERE id = ?
            """,
            (NOW.isoformat(), delivery.id),
        )
        self.connection.commit()

        recovered = Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: NOW + timedelta(minutes=5),
        ).tick()

        stored = self.deliveries.get(delivery.id)
        self.assertEqual(recovered.prepared, 1)
        self.assertEqual(stored.status, "waiting")
        self.assertEqual(stored.attempts, 2)

    def test_unsupported_scheduled_action_never_executes(self) -> None:
        item = self.create_item(
            schedule={"kind": "at", "at": NOW.isoformat()},
            next_fire_at=NOW,
            action={
                "type": "connector",
                "service": "github",
                "action": "open_pr",
            },
        )
        scheduler = Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: NOW,
        )

        result = scheduler.tick()

        delivery = self.deliveries.list_for_item(item.id)[0]
        self.assertEqual(result.failed, 1)
        self.assertEqual(delivery.status, "failed")
        self.assertIn("nothing ran", delivery.last_error)

    def test_scheduled_briefing_prepares_blocks_and_names_delivery_lateness(self) -> None:
        item = self.create_item(
            schedule={"kind": "at", "at": NOW.isoformat()},
            next_fire_at=NOW,
            action={"type": "briefing"},
        )

        class BriefingRuntime:
            def build_briefing_response(self):  # type: ignore[no-untyped-def]
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Briefing",
                    speech="One small pile, sorted.",
                    blocks=(
                        {
                            "type": "feed",
                            "title": "Briefing",
                            "children": [],
                        },
                    ),
                )

        scheduler = Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: NOW,
            prepare_delivery=lambda delivery: prepare_runtime_delivery(
                delivery,
                lambda _user_id: BriefingRuntime(),  # type: ignore[arg-type]
            ),
        )

        result = scheduler.tick()

        delivery = self.deliveries.list_for_item(item.id)[0]
        self.assertEqual(result.prepared, 1)
        self.assertIn("prepared_response", delivery.payload)
        runtime = AssistantRuntime(
            scheduled_item_repository=self.items,
            pending_delivery_repository=self.deliveries,
            schedule_user_id="user-1",
        )
        envelope = DeliveryService(
            self.deliveries,
            lambda _user_id: runtime,
            clock=lambda: NOW + timedelta(minutes=4),
        ).drain("user-1")[0]
        self.assertEqual(envelope.response.blocks[0]["type"], "feed")
        self.assertIn("4 minutes late", envelope.response.speech)

    def test_api_composition_wires_briefing_prepare_seam(self) -> None:
        item = self.create_item(
            schedule={"kind": "at", "at": NOW.isoformat()},
            next_fire_at=NOW,
            action={"type": "briefing"},
        )
        runtime = AssistantRuntime(
            scheduled_item_repository=self.items,
            pending_delivery_repository=self.deliveries,
            schedule_user_id="user-1",
        )
        application = create_app(runtime=runtime)

        result = application.scheduler.tick(NOW)

        delivery = self.deliveries.list_for_item(item.id)[0]
        self.assertEqual(result.prepared, 1)
        self.assertIn("prepared_response", delivery.payload)

    def test_delivery_names_actual_drain_lateness_and_is_claimed_once(self) -> None:
        item = self.create_item(
            schedule={"kind": "at", "at": NOW.isoformat()},
            next_fire_at=NOW,
        )
        scheduler = Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: NOW,
        )
        scheduler.tick()
        runtime = AssistantRuntime(
            scheduled_item_repository=self.items,
            pending_delivery_repository=self.deliveries,
            schedule_user_id="user-1",
        )
        service = DeliveryService(
            self.deliveries,
            lambda _user_id: runtime,
            clock=lambda: NOW + timedelta(minutes=40),
        )

        first = service.drain("user-1")
        second = service.drain("user-1")

        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])
        self.assertIn("40 minutes late", first[0].response.speech)
        self.assertEqual(first[0].response.response_source, "server-schedule-delivery")
        stored_delivery = self.deliveries.list_for_item(item.id)[0]
        self.assertEqual(stored_delivery.delivery_status, "delivered")
        self.assertEqual(stored_delivery.status, "done")

    def test_missed_delivery_names_miss_and_lateness(self) -> None:
        due = NOW - timedelta(hours=7)
        self.create_item(
            schedule={"kind": "at", "at": due.isoformat()},
            next_fire_at=due,
        )
        Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: NOW,
        ).tick()
        runtime = AssistantRuntime(
            scheduled_item_repository=self.items,
            pending_delivery_repository=self.deliveries,
            schedule_user_id="user-1",
        )

        envelope = DeliveryService(
            self.deliveries,
            lambda _user_id: runtime,
            clock=lambda: NOW,
        ).drain("user-1")[0]

        self.assertIn("missed this one", envelope.response.speech.lower())
        self.assertIn("7 hours late", envelope.response.speech)
        self.assertIn("did not pretend", envelope.response.speech)

    def test_delivery_notifier_wakes_only_subscribed_user(self) -> None:
        async def exercise() -> None:
            notifier = DeliveryNotifier()
            queue = notifier.subscribe("user-1")

            await notifier.publish(frozenset({"user-2"}))
            self.assertTrue(queue.empty())
            await notifier.publish(frozenset({"user-1"}))
            self.assertIsNone(queue.get_nowait())

            notifier.unsubscribe("user-1", queue)
            await notifier.publish(frozenset({"user-1"}))
            self.assertTrue(queue.empty())

        asyncio.run(exercise())

    def test_interrupted_delivery_claim_is_reclaimed_after_timeout(self) -> None:
        item = self.create_item(
            schedule={"kind": "at", "at": NOW.isoformat()},
            next_fire_at=NOW,
        )
        Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: NOW,
        ).tick()
        first_claim = self.deliveries.claim_ready_for_user(
            "user-1",
            claimed_at=NOW,
            reclaim_before=NOW - timedelta(minutes=5),
        )
        runtime = AssistantRuntime(
            scheduled_item_repository=self.items,
            pending_delivery_repository=self.deliveries,
            schedule_user_id="user-1",
        )

        recovered = DeliveryService(
            self.deliveries,
            lambda _user_id: runtime,
            clock=lambda: NOW + timedelta(minutes=5),
        ).drain("user-1")

        self.assertEqual(len(first_claim), 1)
        self.assertEqual(len(recovered), 1)
        self.assertEqual(
            self.deliveries.get(first_claim[0].id).delivery_status,
            "delivered",
        )

class SchedulerSettingsTests(unittest.TestCase):
    def test_environment_defaults_are_30_seconds_and_6_hours(self) -> None:
        with patch.dict("os.environ", {}, clear=True):
            settings = SchedulerSettings.from_environment()

        self.assertEqual(settings.tick_seconds, 30)
        self.assertEqual(settings.catchup_max, timedelta(hours=6))

    def test_environment_parses_tick_seconds_and_duration_suffix(self) -> None:
        with patch.dict(
            "os.environ",
            {
                "BLOB_SCHEDULER_TICK_SECONDS": "12.5",
                "BLOB_SCHEDULER_CATCHUP_MAX": "90m",
            },
            clear=True,
        ):
            settings = SchedulerSettings.from_environment()

        self.assertEqual(settings.tick_seconds, 12.5)
        self.assertEqual(settings.catchup_max, timedelta(minutes=90))

    def test_invalid_environment_values_fall_back(self) -> None:
        with patch.dict(
            "os.environ",
            {
                "BLOB_SCHEDULER_TICK_SECONDS": "0",
                "BLOB_SCHEDULER_CATCHUP_MAX": "later",
            },
            clear=True,
        ):
            settings = SchedulerSettings.from_environment()

        self.assertEqual(settings.tick_seconds, 30)
        self.assertEqual(settings.catchup_max, timedelta(hours=6))


if __name__ == "__main__":
    unittest.main()
