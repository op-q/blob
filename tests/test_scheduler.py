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
from server.assistant_api.session import AssistantResponse, FaceState, TerminalMessage
from server.connectors.services import (
    ServiceAction,
    ServiceRegistry,
    ServiceRequest,
    ServiceResult,
)
from server.storage import (
    ConnectorRepository,
    PendingDeliveryRepository,
    ProjectNoteRepository,
    ProjectRepository,
    QueuedTaskRepository,
    ScheduledItemRepository,
    UserRecord,
    UserRepository,
    initialize_database,
)


NOW = datetime(2026, 7, 13, 9, 0, tzinfo=UTC)


class RecordingCodexConnector:
    name = "codex_cloud"
    actions = (
        ServiceAction(name="ask_code", description="Ask Codex."),
        ServiceAction(
            name="submit_task",
            description="Submit coding work.",
            requires_approval=True,
        ),
    )

    def __init__(self) -> None:
        self.requests: list[ServiceRequest] = []

    def run(self, request: ServiceRequest) -> ServiceResult:
        self.requests.append(request)
        return ServiceResult(
            summary="Codex answered.",
            data={"answer": "Stored-project answer.", "model": "fake"},
        )


class RecordingCalendarConnector:
    name = "calendar"
    actions = (
        ServiceAction(name="list_events", description="List calendar events."),
    )

    def __init__(self) -> None:
        self.requests: list[ServiceRequest] = []

    def run(self, request: ServiceRequest) -> ServiceResult:
        self.requests.append(request)
        return ServiceResult(
            summary="Calendar returned one event.",
            data={
                "events": [
                    {
                        "id": "event-1",
                        "summary": "Project A review",
                        "start": "2026-07-14T09:00:00+02:00",
                    }
                ]
            },
        )


class SchedulerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.connection = sqlite3.connect(":memory:", check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(self.connection)
        UserRepository(self.connection).upsert(UserRecord(id="user-1", display_name="O"))
        self.items = ScheduledItemRepository(self.connection)
        self.queued_tasks = QueuedTaskRepository(self.connection)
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

    def fire_task_due(
        self,
        *,
        runtime: AssistantRuntime,
        title: str,
        detail: str = "",
        project_id: str | None = None,
    ):
        task = self.queued_tasks.create(
            user_id="user-1",
            project_id=project_id,
            title=title,
            detail=detail,
        )
        item = self.create_item(
            schedule={"kind": "at", "at": NOW.isoformat()},
            next_fire_at=NOW,
            action={"type": "task_due", "task_id": task.id},
        )
        self.queued_tasks.mark_scheduled(
            user_id="user-1",
            task_id=task.id,
            scheduled_item_id=item.id,
        )
        scheduler = Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: NOW,
            prepare_delivery=lambda delivery: prepare_runtime_delivery(
                delivery,
                lambda _user_id: runtime,
            ),
        )
        scheduler.tick()
        envelope = DeliveryService(
            self.deliveries,
            lambda _user_id: runtime,
            clock=lambda: NOW,
        ).drain("user-1")[0]
        return task, envelope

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
            def build_briefing_response(self, **_kwargs):  # type: ignore[no-untyped-def]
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

    def test_scheduled_task_fire_prepares_due_prompt_and_never_dispatches(self) -> None:
        task = self.queued_tasks.create(
            user_id="user-1",
            title="Fix the scheduler drift",
        )
        item = self.create_item(
            schedule={"kind": "at", "at": NOW.isoformat()},
            next_fire_at=NOW,
            action={"type": "task_due", "task_id": task.id},
        )
        self.queued_tasks.mark_scheduled(
            user_id="user-1",
            task_id=task.id,
            scheduled_item_id=item.id,
        )
        runtime = AssistantRuntime(
            queued_task_repository=self.queued_tasks,
            queued_task_user_id="user-1",
            scheduled_item_repository=self.items,
            pending_delivery_repository=self.deliveries,
            schedule_user_id="user-1",
        )
        scheduler = Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: NOW,
            prepare_delivery=lambda delivery: prepare_runtime_delivery(
                delivery,
                lambda _user_id: runtime,
            ),
        )

        result = scheduler.tick()
        envelope = DeliveryService(
            self.deliveries,
            lambda _user_id: runtime,
            clock=lambda: NOW,
        ).drain("user-1")[0]

        self.assertEqual(result.prepared, 1)
        self.assertIn("Fix the scheduler drift", envelope.response.speech)
        self.assertIn("want me to start it", envelope.response.speech)
        self.assertEqual(self.queued_tasks.get(task.id).status, "queued")
        self.assertIsNone(self.queued_tasks.get(task.id).scheduled_item_id)
        self.assertEqual(runtime.pending_task_due_id, task.id)
        self.assertEqual(runtime.activity_events, [])

    def test_due_yes_dispatches_read_task_with_stored_project_context(self) -> None:
        projects = ProjectRepository(self.connection)
        project_a = projects.create(user_id="user-1", name="Project A")
        project_b = projects.create(user_id="user-1", name="Project B")
        registry = ServiceRegistry()
        codex = RecordingCodexConnector()
        registry.register(codex)
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services={"codex_cloud"},
            queued_task_repository=self.queued_tasks,
            queued_task_user_id="user-1",
            project_repository=projects,
            project_note_repository=ProjectNoteRepository(self.connection),
            project_user_id="user-1",
            current_project_id=project_b.id,
        )

        task, _envelope = self.fire_task_due(
            runtime=runtime,
            title="Explain the retry path",
            detail="Focus on the lease boundary.",
            project_id=project_a.id,
        )

        self.assertEqual(codex.requests, [])
        answer = runtime.respond(TerminalMessage(text="start it"))

        self.assertEqual(answer.caption, "Codex")
        self.assertIn("Stored-project answer", answer.content)
        self.assertEqual(len(codex.requests), 1)
        prompt = str(codex.requests[0].parameters["prompt"])
        self.assertIn("Explain the retry path", prompt)
        self.assertIn("Focus on the lease boundary", prompt)
        self.assertIn("Project: Project A", prompt)
        self.assertNotIn("Project: Project B", prompt)
        self.assertEqual(self.queued_tasks.get(task.id).status, "queued")

    def test_due_write_task_stays_behind_existing_codex_approval(self) -> None:
        registry = ServiceRegistry()
        codex = RecordingCodexConnector()
        registry.register(codex)
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services={"codex_cloud"},
            queued_task_repository=self.queued_tasks,
            queued_task_user_id="user-1",
        )
        self.fire_task_due(
            runtime=runtime,
            title="Refactor and commit the scheduler",
        )

        pending = runtime.respond(TerminalMessage(text="yes"))

        self.assertEqual(codex.requests, [])
        self.assertEqual(pending.caption, "Approval needed")
        self.assertIn("/approve", pending.speech)
        self.assertEqual(len(runtime.pending_approvals), 1)

    def test_due_decline_and_question_send_nothing_and_leave_task_queued(self) -> None:
        registry = ServiceRegistry()
        codex = RecordingCodexConnector()
        registry.register(codex)
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services={"codex_cloud"},
            queued_task_repository=self.queued_tasks,
            queued_task_user_id="user-1",
        )
        declined_task, _ = self.fire_task_due(
            runtime=runtime,
            title="Review the scheduler",
        )

        declined = runtime.respond(TerminalMessage(text="no"))

        self.assertEqual(declined.caption, "Task left queued")
        self.assertEqual(self.queued_tasks.get(declined_task.id).status, "queued")
        self.assertEqual(codex.requests, [])
        self.assertIsNone(runtime.pending_task_due_id)

        question_task, _ = self.fire_task_due(
            runtime=runtime,
            title="Explain the delivery path",
        )
        question = runtime.respond(TerminalMessage(text="what time is it?"))

        self.assertNotEqual(question.caption, "Start due task?")
        self.assertEqual(self.queued_tasks.get(question_task.id).status, "queued")
        self.assertEqual(codex.requests, [])
        self.assertIsNone(runtime.pending_task_due_id)

    def test_banked_tasks_fire_lists_cards_and_run_number_dispatches_selected(self) -> None:
        registry = ServiceRegistry()
        codex = RecordingCodexConnector()
        registry.register(codex)
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services={"codex_cloud"},
            queued_task_repository=self.queued_tasks,
            queued_task_user_id="user-1",
        )
        first = self.queued_tasks.create(
            user_id="user-1",
            title="Explain the first task",
        )
        second = self.queued_tasks.create(
            user_id="user-1",
            title="Explain the selected task",
        )
        item = self.create_item(
            schedule={"kind": "at", "at": NOW.isoformat()},
            next_fire_at=NOW,
            action={"type": "banked_tasks"},
        )
        scheduler = Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: NOW,
            prepare_delivery=lambda delivery: prepare_runtime_delivery(
                delivery,
                lambda _user_id: runtime,
            ),
        )

        result = scheduler.tick()
        self.assertEqual(codex.requests, [])
        envelope = DeliveryService(
            self.deliveries,
            lambda _user_id: runtime,
            clock=lambda: NOW,
        ).drain("user-1")[0]

        self.assertEqual(result.prepared, 1)
        self.assertIn("Tokens should be back", envelope.response.speech)
        self.assertIn("yes to run task 1", envelope.response.speech.lower())
        self.assertIn("run task N", envelope.response.speech)
        self.assertNotIn("Explain the first task", envelope.response.speech)
        self.assertNotIn("Explain the selected task", envelope.response.speech)
        self.assertIn("1. Explain the first task", envelope.response.content)
        self.assertIn("2. Explain the selected task", envelope.response.content)
        self.assertEqual(envelope.response.blocks[0]["type"], "feed")
        self.assertEqual(runtime.pending_banked_task_ids, (first.id, second.id))
        self.assertEqual(codex.requests, [])

        answer = runtime.respond(TerminalMessage(text="run task 2"))

        self.assertEqual(answer.caption, "Codex")
        self.assertEqual(len(codex.requests), 1)
        self.assertIn("Explain the selected task", codex.requests[0].parameters["prompt"])
        self.assertNotIn("Explain the first task", codex.requests[0].parameters["prompt"])
        self.assertEqual(runtime.pending_banked_task_ids, ())
        self.assertEqual(self.items.get(item.id).status, "done")

        runtime.respond(TerminalMessage(text="what's banked?"))
        runtime.respond(TerminalMessage(text="yes"))

        self.assertEqual(len(codex.requests), 2)
        self.assertIn("Explain the first task", codex.requests[1].parameters["prompt"])

    def test_banked_tasks_decline_and_question_leave_the_queue_untouched(self) -> None:
        registry = ServiceRegistry()
        codex = RecordingCodexConnector()
        registry.register(codex)
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services={"codex_cloud"},
            queued_task_repository=self.queued_tasks,
            queued_task_user_id="user-1",
        )
        task = self.queued_tasks.create(
            user_id="user-1",
            title="Explain the guarded path",
        )
        runtime.respond(TerminalMessage(text="what's banked?"))

        question = runtime.respond(TerminalMessage(text="which one should I run?"))

        self.assertNotEqual(question.caption, "Codex")
        self.assertEqual(codex.requests, [])
        self.assertEqual(runtime.pending_banked_task_ids, (task.id,))

        declined = runtime.respond(TerminalMessage(text="no"))

        self.assertEqual(declined.caption, "Banked tasks left alone")
        self.assertEqual(codex.requests, [])
        self.assertEqual(runtime.pending_banked_task_ids, ())
        self.assertEqual(self.queued_tasks.get(task.id).status, "queued")

    def test_scheduled_briefing_keeps_captured_project_after_context_switch(self) -> None:
        user_repository = UserRepository(self.connection)
        projects = ProjectRepository(self.connection)
        runtime = AssistantRuntime(
            scheduled_item_repository=self.items,
            pending_delivery_repository=self.deliveries,
            schedule_user_id="user-1",
            schedule_timezone="Europe/Stockholm",
            schedule_clock=lambda: NOW,
            project_repository=projects,
            project_note_repository=ProjectNoteRepository(self.connection),
            project_user_id="user-1",
            user_repository=user_repository,
        )
        runtime.respond(TerminalMessage(text="create project A"))
        runtime.respond(
            TerminalMessage(text="remind me to give me my briefing tomorrow at 9")
        )
        runtime.respond(TerminalMessage(text="yes"))
        scheduled = self.items.list_for_user("user-1")[0]
        project_a_id = runtime.current_project().id
        self.assertEqual(scheduled.project_id, project_a_id)

        runtime.respond(TerminalMessage(text="create project B"))
        self.assertEqual(runtime.current_project().name, "B")
        due_at = datetime.fromisoformat(scheduled.next_fire_at)
        scheduler = Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: due_at,
            prepare_delivery=lambda delivery: prepare_runtime_delivery(
                delivery,
                lambda _user_id: runtime,
            ),
        )

        scheduler.tick()
        envelope = DeliveryService(
            self.deliveries,
            lambda _user_id: runtime,
            clock=lambda: due_at,
        ).drain("user-1")[0]

        self.assertEqual(runtime.current_project().name, "B")
        self.assertEqual(envelope.response.caption, "A briefing")
        self.assertEqual(envelope.response.current_project, "A")

    def test_scheduled_briefing_uses_captured_project_connector_scope(self) -> None:
        user_repository = UserRepository(self.connection)
        projects = ProjectRepository(self.connection)
        calendar = RecordingCalendarConnector()
        registry = ServiceRegistry()
        registry.register(calendar)
        connections = ConnectorRepository(self.connection)
        connections.seed_from_registry(registry)
        runtime = AssistantRuntime(
            service_registry=registry,
            connector_repository=connections,
            connector_user_id="user-1",
            scheduled_item_repository=self.items,
            pending_delivery_repository=self.deliveries,
            schedule_user_id="user-1",
            schedule_timezone="Europe/Stockholm",
            schedule_clock=lambda: NOW,
            project_repository=projects,
            project_note_repository=ProjectNoteRepository(self.connection),
            project_user_id="user-1",
            user_repository=user_repository,
        )
        runtime.respond(TerminalMessage(text="create project A"))
        project_a = runtime.current_project()
        connections.create_connection(
            user_id="user-1",
            connector_name="calendar",
            project_id=project_a.id,
            status="connected",
        )
        runtime.respond(
            TerminalMessage(text="remind me to give me my briefing tomorrow at 9")
        )
        runtime.respond(TerminalMessage(text="yes"))
        scheduled = self.items.list_for_user("user-1")[0]
        runtime.respond(TerminalMessage(text="create project B"))
        due_at = datetime.fromisoformat(scheduled.next_fire_at)

        Scheduler(
            self.items,
            self.deliveries,
            settings=self.settings,
            clock=lambda: due_at,
            prepare_delivery=lambda delivery: prepare_runtime_delivery(
                delivery,
                lambda _user_id: runtime,
            ),
        ).tick()
        envelope = DeliveryService(
            self.deliveries,
            lambda _user_id: runtime,
            clock=lambda: due_at,
        ).drain("user-1")[0]

        self.assertEqual(runtime.current_project().name, "B")
        self.assertEqual(envelope.response.caption, "A briefing")
        self.assertEqual(envelope.response.current_project, "A")
        self.assertEqual(len(calendar.requests), 1)
        self.assertEqual(calendar.requests[0].action_name, "list_events")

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
