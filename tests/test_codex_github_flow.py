import unittest

from server.assistant_api.runtime import AssistantRuntime
from server.assistant_api.session import TerminalMessage
from server.connectors.services import (
    ServiceAction,
    ServiceRegistry,
    ServiceRequest,
    ServiceResult,
    ServiceResultStatus,
)
from server.reasoning.models import ReasoningResponse


CODEX_ANSWER = "\n".join(
    [
        "Here is the fix.",
        "",
        "app/main.py",
        "```python",
        'print("hi")',
        "```",
    ]
)


class FixedReasoningProvider:
    name = "fixed"

    def __init__(self, response: ReasoningResponse) -> None:
        self.response = response
        self.last_request = None

    def generate(self, request):
        self.last_request = request
        return self.response


class FakeCodexConnector:
    name = "codex_cloud"
    actions = (
        ServiceAction(name="ask_code", description="Ask Codex."),
        ServiceAction(
            name="submit_task",
            description="Submit a coding task.",
            requires_approval=True,
        ),
        ServiceAction(name="check_key", description="Check the stored key."),
    )

    def __init__(self) -> None:
        self.last_request: ServiceRequest | None = None

    def run(self, request: ServiceRequest) -> ServiceResult:
        self.last_request = request
        return ServiceResult(
            summary=CODEX_ANSWER[:100],
            data={"answer": CODEX_ANSWER, "model": "fake"},
        )


class FakeGitHubConnector:
    name = "github"
    actions = (
        ServiceAction(name="read_repo", description="Read repo facts."),
        ServiceAction(
            name="open_pr",
            description="Open a pull request.",
            requires_approval=True,
            risk_level="write",
        ),
    )

    def __init__(self, result: ServiceResult | None = None) -> None:
        self.last_request: ServiceRequest | None = None
        self.result = result or ServiceResult(
            summary="Opened PR #1",
            data={
                "url": "https://github.com/octo/demo/pull/1",
                "number": 1,
                "repo": "octo/demo",
                "branch": "blob/fix-1234",
                "base": "main",
                "files": ["app/main.py"],
            },
        )

    def run(self, request: ServiceRequest) -> ServiceResult:
        self.last_request = request
        return self.result


class CodexGitHubFlowTests(unittest.TestCase):
    def _runtime(self, github_result: ServiceResult | None = None):
        registry = ServiceRegistry()
        codex = FakeCodexConnector()
        github = FakeGitHubConnector(result=github_result)
        registry.register(codex)
        registry.register(github)
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services={"codex_cloud", "github"},
            reasoning_provider=provider,
        )
        return runtime, codex, github, provider

    def test_codex_result_reports_captured_files(self) -> None:
        runtime, codex, _github, provider = self._runtime()

        response = runtime.respond(
            TerminalMessage(text="ask codex to fix the retry bug")
        )

        self.assertIsNone(provider.last_request)
        self.assertIsNotNone(codex.last_request)
        self.assertIn("Caught 1 proposed file", response.speech)
        self.assertIn('"open a PR"', response.speech)

    def test_full_flow_codex_to_pr_under_approval(self) -> None:
        runtime, _codex, github, _provider = self._runtime()
        runtime.respond(TerminalMessage(text="ask codex to fix the retry bug"))

        ask_repo = runtime.respond(
            TerminalMessage(text="open a pull request for this")
        )
        self.assertIn("owner/name", ask_repo.speech)
        self.assertIsNone(github.last_request)

        approval_offer = runtime.respond(TerminalMessage(text="octo/demo"))
        self.assertIsNone(github.last_request)
        self.assertEqual(len(runtime.pending_approvals), 1)
        approval_id = next(iter(runtime.pending_approvals))
        self.assertIn("/approve", approval_offer.speech)

        done = runtime.respond(TerminalMessage(text=f"/approve {approval_id}"))

        self.assertIsNotNone(github.last_request)
        self.assertEqual(github.last_request.action_name, "open_pr")
        self.assertEqual(github.last_request.parameters.get("repo"), "octo/demo")
        self.assertEqual(
            github.last_request.parameters.get("files"),
            {"app/main.py": 'print("hi")\n'},
        )
        self.assertTrue(github.last_request.approved)
        self.assertIn("PR's up", done.speech)
        self.assertIn("https://github.com/octo/demo/pull/1", done.content or "")

    def test_failed_pr_never_claims_success(self) -> None:
        failed = ServiceResult(
            summary="GitHub open_pr failed: HTTP 401: bad credentials",
            data={"error": True},
            status=ServiceResultStatus.FAILED,
        )
        runtime, _codex, github, _provider = self._runtime(github_result=failed)
        runtime.respond(TerminalMessage(text="ask codex to fix the retry bug"))
        runtime.respond(TerminalMessage(text="open a pull request for this"))
        runtime.respond(TerminalMessage(text="octo/demo"))
        approval_id = next(iter(runtime.pending_approvals))

        done = runtime.respond(TerminalMessage(text=f"/approve {approval_id}"))

        self.assertIsNotNone(github.last_request)
        self.assertNotIn("PR's up", done.speech)
        self.assertIn("didn't take it", done.speech)
        self.assertIn("failed", (done.content or "").lower())

    def test_pr_without_codex_change_is_a_truthful_nudge(self) -> None:
        runtime, _codex, github, _provider = self._runtime()

        response = runtime.respond(
            TerminalMessage(text="open a pull request for this")
        )

        self.assertIsNone(github.last_request)
        self.assertEqual(len(runtime.pending_approvals), 0)
        self.assertIn("don't have a proposed change", response.speech)

    def test_project_context_travels_with_codex_dispatch(self) -> None:
        import sqlite3

        from server.storage import (
            ProjectNoteRepository,
            ProjectRepository,
            UserRecord,
            UserRepository,
            initialize_database,
        )

        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)
        user_repository = UserRepository(connection)
        user_repository.upsert(UserRecord(id="user-1", display_name="O"))

        registry = ServiceRegistry()
        codex = FakeCodexConnector()
        registry.register(codex)
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services={"codex_cloud"},
            reasoning_provider=FixedReasoningProvider(
                ReasoningResponse(speech="MODEL SPOKE")
            ),
            project_repository=ProjectRepository(connection),
            project_note_repository=ProjectNoteRepository(connection),
            project_user_id="user-1",
            user_repository=user_repository,
        )
        runtime.respond(TerminalMessage(text="create a project called payments"))
        runtime.respond(
            TerminalMessage(text="remember profile: User prefers small, reviewed diffs.")
        )

        runtime.respond(TerminalMessage(text="ask codex to fix the retry bug"))

        prompt = str(codex.last_request.parameters.get("prompt"))
        self.assertIn("fix the retry bug", prompt)
        self.assertIn("User profile:", prompt)
        self.assertIn("small, reviewed diffs", prompt)
        self.assertIn("Project: payments", prompt)
        self.assertIn("Overview:", prompt)


class ClaudeHandoffTests(unittest.TestCase):
    def test_handoff_without_task_storage_is_truthful(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="ask claude to review this"))

        self.assertIsNone(provider.last_request)
        self.assertIn("No live Claude connector", response.speech)

    def test_handoff_with_active_task_builds_real_packet(self) -> None:
        import sqlite3

        from server.storage import (
            TaskRepository,
            UserRecord,
            UserRepository,
            initialize_database,
        )

        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)
        UserRepository(connection).upsert(UserRecord(id="user-1", display_name="O"))
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(
            reasoning_provider=provider,
            task_repository=TaskRepository(connection),
            task_user_id="user-1",
        )
        runtime.respond(TerminalMessage(text="/task start ship the demo"))

        response = runtime.respond(TerminalMessage(text="review this with claude"))

        self.assertIsNone(provider.last_request)
        self.assertIn("No live Claude connector", response.speech)
        self.assertIn("Objective:", response.content or "")
        self.assertIn("ship the demo", response.content or "")


if __name__ == "__main__":
    unittest.main()
