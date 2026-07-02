import unittest
from unittest import mock

from server.assistant_api.runtime import (
    AssistantRuntime,
    extract_proposed_files,
)
from server.assistant_api.session import TerminalMessage
from server.connectors.github import GitHubConnector
from server.connectors.services import (
    ServiceAction,
    ServiceRegistry,
    ServiceRequest,
    ServiceResult,
    ServiceResultStatus,
)


class FakeGitHubApi:
    """Records calls and plays back a canned branch + PR flow."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.payloads: dict[str, dict] = {}

    def __call__(self, method: str, path: str, token: str, payload=None) -> dict:
        self.calls.append((method, path))
        if payload is not None:
            self.payloads[f"{method} {path}"] = payload

        if method == "GET" and path == "/repos/octo/widgets":
            return {
                "full_name": "octo/widgets",
                "default_branch": "main",
                "description": "widget pile",
                "private": False,
            }
        if method == "GET" and path.startswith("/repos/octo/widgets/git/ref/heads/"):
            return {"object": {"sha": "base-sha"}}
        if method == "POST" and path == "/repos/octo/widgets/git/refs":
            return {}
        if method == "GET" and path.startswith("/repos/octo/widgets/contents/"):
            if "existing.py" in path:
                return {"sha": "old-file-sha"}
            raise RuntimeError("GitHub HTTP 404: Not Found")
        if method == "PUT" and path.startswith("/repos/octo/widgets/contents/"):
            return {}
        if method == "POST" and path == "/repos/octo/widgets/pulls":
            return {
                "number": 7,
                "html_url": "https://github.com/octo/widgets/pull/7",
            }
        raise RuntimeError(f"unexpected call {method} {path}")


class GitHubConnectorTests(unittest.TestCase):
    def test_no_token_returns_needs_config_without_http(self) -> None:
        connector = GitHubConnector()
        with mock.patch("server.connectors.github._github_json") as api:
            result = connector.run(
                ServiceRequest(
                    service_name="github",
                    action_name="read_repo",
                    parameters={"repo": "octo/widgets"},
                )
            )

        self.assertEqual(result.status, ServiceResultStatus.NEEDS_CONFIG)
        self.assertIn("personal access token", result.summary)
        api.assert_not_called()

    def test_read_repo_returns_metadata(self) -> None:
        connector = GitHubConnector()
        api = FakeGitHubApi()
        with mock.patch("server.connectors.github._github_json", side_effect=api):
            result = connector.run(
                ServiceRequest(
                    service_name="github",
                    action_name="read_repo",
                    parameters={"repo": "octo/widgets"},
                    credentials={"key": "ghp_test"},
                )
            )

        self.assertTrue(result.ok)
        self.assertEqual(result.data["default_branch"], "main")
        self.assertEqual(result.data["repo"], "octo/widgets")

    def test_open_pr_creates_branch_commits_files_and_opens_pr(self) -> None:
        connector = GitHubConnector()
        api = FakeGitHubApi()
        with mock.patch("server.connectors.github._github_json", side_effect=api):
            result = connector.run(
                ServiceRequest(
                    service_name="github",
                    action_name="open_pr",
                    parameters={
                        "repo": "octo/widgets",
                        "title": "Fix retry loop",
                        "files": {
                            "src/new.py": "print('new')\n",
                            "src/existing.py": "print('update')\n",
                        },
                    },
                    credentials={"key": "ghp_test"},
                )
            )

        self.assertTrue(result.ok)
        self.assertEqual(result.data["number"], 7)
        self.assertEqual(
            result.data["url"], "https://github.com/octo/widgets/pull/7"
        )
        self.assertTrue(str(result.data["branch"]).startswith("blob/fix-retry-loop"))
        self.assertEqual(result.data["files"], ["src/existing.py", "src/new.py"])

        methods = [call for call in api.calls]
        self.assertIn(("POST", "/repos/octo/widgets/git/refs"), methods)
        self.assertIn(("POST", "/repos/octo/widgets/pulls"), methods)
        # The existing file update carries the current blob sha; the new file
        # does not.
        existing_put = next(
            payload
            for key, payload in api.payloads.items()
            if key.startswith("PUT") and "existing.py" in key
        )
        new_put = next(
            payload
            for key, payload in api.payloads.items()
            if key.startswith("PUT") and "new.py" in key
        )
        self.assertEqual(existing_put["sha"], "old-file-sha")
        self.assertNotIn("sha", new_put)
        pull_payload = api.payloads["POST /repos/octo/widgets/pulls"]
        self.assertEqual(pull_payload["base"], "main")
        self.assertEqual(pull_payload["title"], "Fix retry loop")

    def test_open_pr_missing_input_names_whats_missing(self) -> None:
        connector = GitHubConnector()
        result = connector.run(
            ServiceRequest(
                service_name="github",
                action_name="open_pr",
                parameters={"repo": "octo/widgets"},
                credentials={"key": "ghp_test"},
            )
        )

        self.assertEqual(result.status, ServiceResultStatus.MISSING_INPUT)
        self.assertIn("title", result.summary)
        self.assertIn("file", result.summary)

    def test_open_pr_api_error_is_failed_result(self) -> None:
        connector = GitHubConnector()

        def broken(method, path, token, payload=None):
            raise RuntimeError("GitHub HTTP 403: forbidden")

        with mock.patch("server.connectors.github._github_json", side_effect=broken):
            result = connector.run(
                ServiceRequest(
                    service_name="github",
                    action_name="open_pr",
                    parameters={
                        "repo": "octo/widgets",
                        "title": "Fix retry loop",
                        "files": {"src/new.py": "print('new')\n"},
                    },
                    credentials={"key": "ghp_test"},
                )
            )

        self.assertEqual(result.status, ServiceResultStatus.FAILED)
        self.assertIn("403", result.summary)


class ExtractProposedFilesTests(unittest.TestCase):
    def test_path_before_fence_is_extracted(self) -> None:
        answer = (
            "Update `src/retry.py` like this:\n"
            "```python\n"
            "def retry():\n"
            "    return True\n"
            "```\n"
        )

        files = extract_proposed_files(answer)

        self.assertEqual(list(files), ["src/retry.py"])
        self.assertIn("def retry():", files["src/retry.py"])

    def test_path_in_fence_info_and_leading_comment(self) -> None:
        answer = (
            "```src/alpha.ts\n"
            "export const a = 1;\n"
            "```\n"
            "Then this one:\n"
            "```python\n"
            "# scripts/beta.py\n"
            "print('b')\n"
            "```\n"
        )

        files = extract_proposed_files(answer)

        self.assertEqual(sorted(files), ["scripts/beta.py", "src/alpha.ts"])

    def test_prose_without_files_yields_nothing(self) -> None:
        answer = "Use a cache, e.g. an LRU. No code needed."

        self.assertEqual(extract_proposed_files(answer), {})


class FakeCodexConnector:
    name = "codex_cloud"
    actions = (
        ServiceAction(name="ask_code", description="Ask Codex a coding question."),
        ServiceAction(
            name="submit_task",
            description="Submit a coding task.",
            requires_approval=True,
        ),
    )

    def run(self, request: ServiceRequest) -> ServiceResult:
        answer = (
            "Change `src/retry.py`:\n"
            "```python\n"
            "def retry():\n"
            "    return True\n"
            "```\n"
        )
        return ServiceResult(summary="done", data={"answer": answer, "model": "m"})


class GitHubDoLoopTests(unittest.TestCase):
    def _runtime(self, connected: set[str] | None = None) -> AssistantRuntime:
        registry = ServiceRegistry()
        registry.register(GitHubConnector())
        registry.register(FakeCodexConnector())
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services=connected if connected is not None else {"github"},
        )
        # No connector repository in these tests; stand in for the stored,
        # encrypted personal access token.
        runtime.connector_credentials = lambda name: {"key": "ghp_test"}
        return runtime

    def test_github_needs_connection_before_execution(self) -> None:
        runtime = self._runtime(connected=set())

        response = runtime.respond(
            TerminalMessage(text="/github repo octo/widgets")
        )

        self.assertIn("connect", response.speech.lower())

    def test_pr_without_a_codex_change_is_truthful(self) -> None:
        runtime = self._runtime()

        response = runtime.respond(
            TerminalMessage(text="/github pr octo/widgets Fix retry loop")
        )

        self.assertIn("Ask Codex", response.speech)
        self.assertEqual(runtime.pending_approvals, {})

    def test_codex_answer_is_remembered_for_the_pr(self) -> None:
        runtime = self._runtime(connected={"github", "codex_cloud"})

        runtime.respond(TerminalMessage(text="/codex how do I fix the retry?"))

        self.assertIn("src/retry.py", runtime.last_codex_answer)

    def test_pr_from_codex_change_requires_approval_then_opens(self) -> None:
        runtime = self._runtime(connected={"github", "codex_cloud"})
        runtime.respond(TerminalMessage(text="/codex how do I fix the retry?"))

        pending = runtime.respond(
            TerminalMessage(text="/github pr octo/widgets Fix retry loop")
        )

        self.assertIn("approve", pending.speech.lower())
        self.assertEqual(len(runtime.pending_approvals), 1)
        approval_id, stored = next(iter(runtime.pending_approvals.items()))
        self.assertEqual(stored.action_name, "open_pr")
        self.assertEqual(list(stored.parameters["files"]), ["src/retry.py"])

        api = FakeGitHubApi()
        with mock.patch("server.connectors.github._github_json", side_effect=api):
            approved = runtime.respond(
                TerminalMessage(text=f"/approve {approval_id}")
            )

        self.assertIn("PR's up", approved.speech)
        self.assertIn("https://github.com/octo/widgets/pull/7", approved.content)
        self.assertIn(("POST", "/repos/octo/widgets/pulls"), api.calls)

    def test_natural_language_pr_asks_for_repo_then_opens(self) -> None:
        runtime = self._runtime(connected={"github", "codex_cloud"})
        runtime.respond(TerminalMessage(text="/codex how do I fix the retry?"))

        ask = runtime.respond(TerminalMessage(text="nice, open a pull request"))
        self.assertIn("owner/name", ask.speech)
        self.assertTrue(runtime.reflex_state.awaiting_github_pr_repo)

        runtime.respond(TerminalMessage(text="octo/widgets"))

        self.assertFalse(runtime.reflex_state.awaiting_github_pr_repo)
        self.assertEqual(len(runtime.pending_approvals), 1)
        stored = next(iter(runtime.pending_approvals.values()))
        self.assertEqual(stored.parameters["repo"], "octo/widgets")
        self.assertEqual(stored.parameters["title"], "Update src/retry.py")

    def test_natural_language_pr_with_repo_in_message(self) -> None:
        runtime = self._runtime(connected={"github", "codex_cloud"})
        runtime.respond(TerminalMessage(text="/codex how do I fix the retry?"))

        runtime.respond(TerminalMessage(text="open a pr for that on octo/widgets"))

        self.assertEqual(len(runtime.pending_approvals), 1)
        stored = next(iter(runtime.pending_approvals.values()))
        self.assertEqual(stored.parameters["repo"], "octo/widgets")

    def test_natural_language_pr_without_change_is_truthful(self) -> None:
        runtime = self._runtime()

        response = runtime.respond(TerminalMessage(text="can you open a pr?"))

        self.assertIn("Ask Codex", response.speech)
        self.assertFalse(runtime.reflex_state.awaiting_github_pr_repo)

    def test_pr_question_is_not_hijacked(self) -> None:
        runtime = self._runtime()

        runtime.respond(TerminalMessage(text="what is a pull request?"))

        # No PR intent: the question falls through to conversation, so no
        # repo prompt and no pending approval.
        self.assertFalse(runtime.reflex_state.awaiting_github_pr_repo)
        self.assertEqual(runtime.pending_approvals, {})

    def test_read_repo_splits_voice_from_content(self) -> None:
        runtime = self._runtime()
        api = FakeGitHubApi()

        with mock.patch("server.connectors.github._github_json", side_effect=api):
            response = runtime.respond(
                TerminalMessage(text="/github repo octo/widgets")
            )

        self.assertIn("octo/widgets", response.content)
        self.assertIn("main", response.content)
        self.assertNotIn("octo/widgets", response.speech)


if __name__ == "__main__":
    unittest.main()
