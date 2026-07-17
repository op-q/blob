import sqlite3
import unittest
from unittest import mock

from server.assistant_api.runtime import (
    AssistantRuntime,
    response_for_connector_execution,
)
from server.assistant_api.session import TerminalMessage
from server.connectors.services import (
    ServiceAction,
    ServiceRegistry,
    ServiceRequest,
    ServiceResult,
)
from server.storage import (
    ConnectorRepository,
    ProjectNoteRepository,
    ProjectRepository,
    QueuedTaskRepository,
    UserRecord,
    UserRepository,
    initialize_database,
)


class RecordingSearchConnector:
    name = "web_search"
    actions = (
        ServiceAction(name="search_pages", description="Search pages."),
    )

    def __init__(self) -> None:
        self.requests: list[ServiceRequest] = []

    def run(self, request: ServiceRequest) -> ServiceResult:
        self.requests.append(request)
        return ServiceResult(
            summary="Scoped search ran.",
            data={"pages": [], "credential": request.credentials.get("key", "")},
        )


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
            data={"answer": "Captured scope used."},
        )


class RecordingMcpConnector:
    name = "projecttools"
    actions = (
        ServiceAction(name="search_notes", description="Search project notes."),
    )

    def __init__(self) -> None:
        self.requests: list[ServiceRequest] = []

    def run(self, request: ServiceRequest) -> ServiceResult:
        self.requests.append(request)
        return ServiceResult(summary="Project MCP search ran.")


class ProjectConnectorScopeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(self.connection)
        self.users = UserRepository(self.connection)
        self.users.upsert(UserRecord(id="user-1", display_name="O"))
        self.projects = ProjectRepository(self.connection)
        self.notes = ProjectNoteRepository(self.connection)
        self.connector = RecordingSearchConnector()
        self.registry = ServiceRegistry()
        self.registry.register(self.connector)
        self.connections = ConnectorRepository(self.connection)
        self.connections.seed_from_registry(self.registry)
        self.project_a = self.projects.create(user_id="user-1", name="A")
        self.project_b = self.projects.create(user_id="user-1", name="B")

    def tearDown(self) -> None:
        self.connection.close()

    def runtime(self, *, with_queue: bool = False) -> AssistantRuntime:
        return AssistantRuntime(
            service_registry=self.registry,
            connector_repository=self.connections,
            connector_user_id="user-1",
            user_repository=self.users,
            project_repository=self.projects,
            project_note_repository=self.notes,
            project_user_id="user-1",
            queued_task_repository=(
                QueuedTaskRepository(self.connection) if with_queue else None
            ),
            queued_task_user_id="user-1" if with_queue else None,
        )

    def test_project_connection_is_refused_in_other_project_and_global_mode(self) -> None:
        self.connections.create_connection(
            user_id="user-1",
            connector_name="web_search",
            project_id=self.project_a.id,
            status="connected",
        )
        runtime = self.runtime()
        runtime.enter_project(self.project_b)

        project_b = runtime.respond(TerminalMessage(text="search Blob docs"))
        runtime.respond(TerminalMessage(text="leave project"))
        global_mode = runtime.respond(TerminalMessage(text="search Blob docs"))

        self.assertIn("connected to project A only", project_b.speech)
        self.assertIn("unavailable in project B", project_b.speech)
        self.assertIn("connected to project A only", global_mode.speech)
        self.assertIn("unavailable in global mode", global_mode.speech)
        self.assertEqual(self.connector.requests, [])

    def test_global_connection_is_usable_inside_project(self) -> None:
        self.connections.create_connection(
            user_id="user-1",
            connector_name="web_search",
            status="connected",
        )
        runtime = self.runtime()
        runtime.enter_project(self.project_b)

        response = runtime.respond(TerminalMessage(text="search Blob docs"))

        self.assertEqual(len(self.connector.requests), 1)
        self.assertIn("Scoped search ran", response.speech)
        self.assertIn("connected (global)", runtime.respond_with_connector_status().content)

    def test_project_credentials_override_global_then_global_falls_back(self) -> None:
        self.connections.create_connection(
            user_id="user-1",
            connector_name="web_search",
            status="connected",
            credentials_encrypted="global-key",
        )
        self.connections.create_connection(
            user_id="user-1",
            connector_name="web_search",
            project_id=self.project_a.id,
            status="connected",
            credentials_encrypted="project-key",
        )
        runtime = self.runtime()

        with mock.patch(
            "server.auth.encryption.safe_decrypt_with_salt",
            side_effect=lambda token, _salt, _user_id: {"key": token},
        ):
            runtime.enter_project(self.project_a)
            runtime.respond(TerminalMessage(text="search project docs"))
            runtime.enter_project(self.project_b)
            runtime.respond(TerminalMessage(text="search global docs"))

        self.assertEqual(self.connector.requests[0].credentials["key"], "project-key")
        self.assertEqual(self.connector.requests[1].credentials["key"], "global-key")

    def test_grounding_status_and_project_card_name_scope(self) -> None:
        self.connections.create_connection(
            user_id="user-1",
            connector_name="web_search",
            project_id=self.project_a.id,
            status="connected",
        )
        runtime = self.runtime()
        runtime.enter_project(self.project_a)

        grounding = "\n".join(runtime.connector_grounding_lines())
        status = runtime.respond_with_connector_status()
        card = runtime.respond(TerminalMessage(text="project"))

        self.assertIn("web search: connected (project A)", grounding)
        self.assertIn("web search: connected (project A)", status.content)
        self.assertIn("Connectors: web_search", card.content)

        runtime.enter_project(self.project_b)
        other_status = runtime.respond_with_connector_status()
        self.assertIn(
            "web search: not_connected (project A only)",
            other_status.content,
        )

    def test_connect_scope_is_asked_not_assumed_and_project_answer_is_prepared(self) -> None:
        runtime = self.runtime()
        runtime.enter_project(self.project_a)

        asked = runtime.respond(TerminalMessage(text="connect web search"))
        ambiguous = runtime.respond(TerminalMessage(text="yes"))
        selected = runtime.respond(TerminalMessage(text="this project"))

        self.assertIn("project A only, or globally", asked.speech)
        self.assertIn("One scope, two ways to say it", ambiguous.speech)
        self.assertEqual(selected.needs_connect, "web_search")
        self.assertIn("project A only", selected.speech)
        self.assertIsNone(
            self.connections.get_connection(
                "user-1",
                "web_search",
                project_id=self.project_a.id,
            )
        )
        self.assertEqual(
            runtime.prepared_connector_scope_payloads()["web_search"],
            {
                "scope": "project",
                "project_id": self.project_a.id,
                "project_name": "A",
            },
        )

    def test_scope_answer_accepts_project_name_number_and_bare_project(self) -> None:
        for answer in ("A only", "project A", "1", "project"):
            with self.subTest(answer=answer):
                runtime = self.runtime()
                runtime.enter_project(self.project_a)

                asked = runtime.respond(TerminalMessage(text="connect web search"))
                selected = runtime.respond(TerminalMessage(text=answer))

                self.assertIn("1. Project A only", asked.content or "")
                self.assertIn("project A only", selected.speech)
                self.assertEqual(
                    runtime.prepared_connector_scope_payloads()["web_search"][
                        "scope"
                    ],
                    "project",
                )

    def test_scope_answer_number_two_selects_global(self) -> None:
        runtime = self.runtime()
        runtime.enter_project(self.project_a)

        runtime.respond(TerminalMessage(text="connect web search"))
        selected = runtime.respond(TerminalMessage(text="2"))

        self.assertEqual(
            runtime.prepared_connector_scope_payloads()["web_search"]["scope"],
            "global",
        )
        self.assertNotIn("project A only", selected.speech)

    def test_scope_answer_beats_generic_project_command_dispatch(self) -> None:
        runtime = self.runtime()
        runtime.enter_project(self.project_a)

        runtime.respond(TerminalMessage(text="connect web search"))
        selected = runtime.respond(TerminalMessage(text="project"))

        # "project" must answer the pending scope question, not dump the
        # current-project detail view (the 2026-07-17 log regression).
        self.assertNotIn("Current project:", selected.speech)
        self.assertIn("project A only", selected.speech)

    def test_topic_change_mid_scope_falls_through_and_reconnect_reasks(self) -> None:
        runtime = self.runtime()
        runtime.enter_project(self.project_a)

        runtime.respond(TerminalMessage(text="connect web search"))
        question = runtime.respond(
            TerminalMessage(text="wait, what does web search even do?")
        )
        reasked = runtime.respond(TerminalMessage(text="connect web search"))
        selected = runtime.respond(TerminalMessage(text="1"))

        # The question is not treated as a failed scope answer.
        self.assertNotIn("One scope", question.speech)
        self.assertIn("only, or globally", reasked.speech)
        self.assertEqual(
            runtime.prepared_connector_scope_payloads()["web_search"]["scope"],
            "project",
        )
        self.assertIn("project A only", selected.speech)

    def test_two_unparseable_scope_answers_cancel_the_question(self) -> None:
        runtime = self.runtime()
        runtime.enter_project(self.project_a)

        runtime.respond(TerminalMessage(text="connect web search"))
        first = runtime.respond(TerminalMessage(text="whats a scope"))
        second = runtime.respond(TerminalMessage(text="i dont get it"))

        self.assertIn("One scope, two ways to say it", first.speech)
        self.assertIn("left the connector alone", second.speech)
        self.assertIsNone(runtime.pending_connector_scope_name)

    def test_explicit_and_slash_connect_scopes_write_exact_rows_and_project_label(self) -> None:
        runtime = self.runtime()
        runtime.enter_project(self.project_a)

        asked = runtime.respond(
            TerminalMessage(text="/connect connector web_search")
        )
        project_connected = runtime.respond(TerminalMessage(text="this project"))
        global_connected = runtime.respond(
            TerminalMessage(text="/connect connector web_search globally")
        )

        self.assertIn("project A only, or globally", asked.speech)
        self.assertIn("project A only", project_connected.speech)
        self.assertIn("globally", global_connected.speech)
        self.assertEqual(
            self.connections.get_connection(
                "user-1",
                "web_search",
                project_id=self.project_a.id,
            ).status,
            "connected",
        )
        self.assertEqual(
            self.connections.get_connection("user-1", "web_search").status,
            "connected",
        )
        self.assertEqual(
            [record.connector_name for record in self.projects.list_connectors(self.project_a.id)],
            ["web_search"],
        )

    def test_explicit_natural_scope_phrases_skip_the_question(self) -> None:
        runtime = self.runtime()
        runtime.enter_project(self.project_a)

        project_response = runtime.respond(
            TerminalMessage(text="connect web search for this project")
        )
        project_scope = runtime.prepared_connector_scope_payloads()["web_search"]
        global_response = runtime.respond(
            TerminalMessage(text="connect web search globally")
        )
        global_scope = runtime.prepared_connector_scope_payloads()["web_search"]

        self.assertEqual(project_response.needs_connect, "web_search")
        self.assertNotIn("or globally", project_response.speech)
        self.assertEqual(project_scope["scope"], "project")
        self.assertEqual(project_scope["project_id"], self.project_a.id)
        self.assertEqual(global_response.needs_connect, "web_search")
        self.assertNotIn("project A only, or globally", global_response.speech)
        self.assertEqual(global_scope, {"scope": "global"})

    def test_disconnect_edits_one_scope_and_names_what_remains(self) -> None:
        self.connections.create_connection(
            user_id="user-1",
            connector_name="web_search",
            status="connected",
        )
        self.connections.create_connection(
            user_id="user-1",
            connector_name="web_search",
            project_id=self.project_a.id,
            status="connected",
        )
        runtime = self.runtime()
        runtime.enter_project(self.project_a)

        scoped = runtime.respond(
            TerminalMessage(text="disconnect web search from this project")
        )
        global_response = runtime.respond(
            TerminalMessage(text="disconnect web search globally")
        )

        self.assertIn("disconnected to project A only", scoped.speech)
        self.assertIn("remains connected globally", scoped.speech)
        self.assertEqual(
            self.connections.get_connection(
                "user-1",
                "web_search",
                project_id=self.project_a.id,
            ).status,
            "not_connected",
        )
        self.assertIn("disconnected globally", global_response.speech)
        self.assertEqual(
            self.connections.get_connection("user-1", "web_search").status,
            "not_connected",
        )

    def test_mcp_admission_asks_scope_and_shared_gate_hides_it_elsewhere(self) -> None:
        runtime = self.runtime()
        runtime.enter_project(self.project_a)
        asked = runtime.respond(
            TerminalMessage(
                text=(
                    "connect mcp ProjectTools "
                    "docs=https://github.com/blob/projecttools-mcp "
                    "transport=stdio command=fake-projecttools-mcp "
                    "auth=env actions=search_notes"
                )
            )
        )

        admitted = runtime.respond(TerminalMessage(text="this project"))

        definition = self.connections.get_definition("projecttools")
        scoped_connection = self.connections.get_connection(
            "user-1",
            "projecttools",
            project_id=self.project_a.id,
        )
        self.assertIn("project A only, or globally", asked.speech)
        self.assertNotIn("pending_review", admitted.speech)
        self.assertIn("Saved connector: projecttools (pending_review)", admitted.content)
        self.assertIn("Scope: to project A only", admitted.content)
        self.assertEqual(definition.source_type, "mcp")
        self.assertEqual(scoped_connection.status, "connected")
        self.assertIsNone(
            self.connections.get_connection("user-1", "projecttools")
        )
        self.assertIn(
            "projecttools",
            [record.connector_name for record in self.projects.list_connectors(self.project_a.id)],
        )

        self.connections.update_definition_status(
            "projecttools",
            status="accepted",
            status_message="Accepted for the fake execution proof.",
            verification_status="passed",
            verification_message="Accepted for the fake execution proof.",
        )
        fake_mcp = RecordingMcpConnector()
        self.registry.register(fake_mcp)
        in_project = runtime.execute_connector(
            ServiceRequest(service_name="projecttools", action_name="search_notes"),
            project_id=self.project_a.id,
        )
        in_other_project = response_for_connector_execution(
            runtime.execute_connector(
                ServiceRequest(service_name="projecttools", action_name="search_notes"),
                project_id=self.project_b.id,
            ),
            caption="Project MCP",
        )
        in_global = response_for_connector_execution(
            runtime.execute_connector(
                ServiceRequest(service_name="projecttools", action_name="search_notes"),
                project_id=None,
            ),
            caption="Project MCP",
        )

        self.assertIsNotNone(in_project.result)
        self.assertEqual(len(fake_mcp.requests), 1)
        self.assertIn("connected to project A only", in_other_project.speech)
        self.assertIn("unavailable in project B", in_other_project.speech)
        self.assertIn("connected to project A only", in_global.speech)
        self.assertIn("unavailable in global mode", in_global.speech)

    def test_exit_to_global_flips_capability_scope(self) -> None:
        self.connections.create_connection(
            user_id="user-1",
            connector_name="web_search",
            project_id=self.project_a.id,
            status="connected",
        )
        runtime = self.runtime()
        runtime.enter_project(self.project_a)

        inside = runtime.respond(TerminalMessage(text="what can you do?"))
        exited = runtime.respond(TerminalMessage(text="go global"))
        outside = runtime.respond(TerminalMessage(text="what can you do?"))

        self.assertIn("web search: connected (project A)", inside.content)
        self.assertIn("Back to global", exited.speech)
        self.assertIn(
            "web search: not_connected (project A only)",
            outside.content,
        )

    def test_queued_dispatch_uses_task_project_after_context_switch(self) -> None:
        codex = RecordingCodexConnector()
        registry = ServiceRegistry()
        registry.register(codex)
        self.connections.seed_from_registry(registry)
        self.connections.create_connection(
            user_id="user-1",
            connector_name="codex_cloud",
            project_id=self.project_a.id,
            status="connected",
            credentials_encrypted="project-a-key",
        )
        tasks = QueuedTaskRepository(self.connection)
        task = tasks.create(
            user_id="user-1",
            project_id=self.project_a.id,
            title="Explain the captured scope",
        )
        runtime = AssistantRuntime(
            service_registry=registry,
            connector_repository=self.connections,
            connector_user_id="user-1",
            user_repository=self.users,
            project_repository=self.projects,
            project_note_repository=self.notes,
            project_user_id="user-1",
            queued_task_repository=tasks,
            queued_task_user_id="user-1",
        )
        runtime.enter_project(self.project_b)

        with mock.patch(
            "server.auth.encryption.safe_decrypt_with_salt",
            return_value={"key": "project-a-key"},
        ):
            response = runtime._dispatch_queued_task(task.id)

        self.assertEqual(response.caption, "Codex")
        self.assertEqual(len(codex.requests), 1)
        self.assertEqual(codex.requests[0].credentials["key"], "project-a-key")
        self.assertIn("Project: A", codex.requests[0].parameters["prompt"])

    def test_queued_approval_keeps_captured_project_scope(self) -> None:
        codex = RecordingCodexConnector()
        registry = ServiceRegistry()
        registry.register(codex)
        self.connections.seed_from_registry(registry)
        self.connections.create_connection(
            user_id="user-1",
            connector_name="codex_cloud",
            project_id=self.project_a.id,
            status="connected",
            credentials_encrypted="project-a-key",
        )
        tasks = QueuedTaskRepository(self.connection)
        task = tasks.create(
            user_id="user-1",
            project_id=self.project_a.id,
            title="Refactor and commit the captured scope",
        )
        runtime = AssistantRuntime(
            service_registry=registry,
            connector_repository=self.connections,
            connector_user_id="user-1",
            user_repository=self.users,
            project_repository=self.projects,
            project_note_repository=self.notes,
            project_user_id="user-1",
            queued_task_repository=tasks,
            queued_task_user_id="user-1",
        )
        runtime.enter_project(self.project_b)

        with mock.patch(
            "server.auth.encryption.safe_decrypt_with_salt",
            return_value={"key": "project-a-key"},
        ):
            pending = runtime._dispatch_queued_task(task.id)
            approval_id = next(iter(runtime.pending_approvals))
            approved = runtime.respond(
                TerminalMessage(text=f"/approve {approval_id}")
            )

        self.assertEqual(pending.caption, "Approval needed")
        self.assertEqual(approved.caption, "Codex")
        self.assertEqual(len(codex.requests), 1)
        self.assertEqual(codex.requests[0].credentials["key"], "project-a-key")


if __name__ == "__main__":
    unittest.main()
