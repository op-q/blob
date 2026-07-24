import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from server.autopilot.executor import AutopilotExecutor
from server.autopilot.reviewer import (
    AutopilotReview,
    AutopilotReviewer,
    UNREADABLE_REVIEWER_VERDICT,
    parse_reviewer_verdict,
)
from server.reasoning.models import ReasoningRequest, ReasoningResponse


class RecordingProvider:
    name = "review-test"

    def __init__(self, speech: str, *, error: Exception | None = None) -> None:
        self.speech = speech
        self.error = error
        self.requests: list[ReasoningRequest] = []

    def generate(self, request: ReasoningRequest) -> ReasoningResponse:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return ReasoningResponse(speech=self.speech)


class RecordingReviewer:
    def __init__(self, verdict: AutopilotReview) -> None:
        self.verdict = verdict
        self.calls: list[dict[str, str]] = []

    def review(self, *, task: str, packet: str, staged_diff: str) -> AutopilotReview:
        self.calls.append(
            {"task": task, "packet": packet, "staged_diff": staged_diff}
        )
        return self.verdict


class AutopilotReviewerTests(unittest.TestCase):
    def test_review_is_one_isolated_call_with_full_inputs(self) -> None:
        provider = RecordingProvider('{"verdict":"approve","reasons":[]}')
        reviewer = AutopilotReviewer(provider)

        result = reviewer.review(
            task="tighten the gate",
            packet="bounded packet",
            staged_diff="diff --git a/new.py b/new.py\n+added line",
        )

        self.assertTrue(result.approved)
        self.assertEqual(len(provider.requests), 1)
        request = provider.requests[0]
        self.assertEqual(len(request.messages), 2)
        self.assertEqual(request.messages[0].role, "system")
        self.assertIn("review-only", request.messages[0].content)
        self.assertIn("never grant permission", request.messages[0].content)
        payload = json.loads(request.messages[1].content)
        self.assertEqual(payload["task"], "tighten the gate")
        self.assertEqual(payload["delegation_packet"], "bounded packet")
        self.assertIn("added line", payload["staged_diff"])
        self.assertEqual(request.available_services, [])
        self.assertEqual(request.work_scope, "none")

    def test_strict_parser_accepts_complete_reject_with_reasons(self) -> None:
        result = parse_reviewer_verdict(
            '{"verdict":"reject","reasons":["unsafe edge", "missing test"]}'
        )

        self.assertFalse(result.approved)
        self.assertEqual(result.reasons, ("unsafe edge", "missing test"))

    def test_garbage_or_partial_verdict_never_approves(self) -> None:
        replies = (
            "approve",
            "```json\n{\"verdict\":\"approve\",\"reasons\":[]}\n```",
            '{"verdict":"approve"}',
            '{"verdict":"approve","reasons":["looks fine"]}',
            '{"verdict":"reject","reasons":[]}',
            '{"verdict":"approve","reasons":[],"extra":true}',
            '{"verdict":"APPROVE","reasons":[]}',
        )

        for reply in replies:
            with self.subTest(reply=reply):
                result = parse_reviewer_verdict(reply)
                self.assertFalse(result.approved)
                self.assertEqual(result.reasons, (UNREADABLE_REVIEWER_VERDICT,))

    def test_provider_failure_is_an_unreadable_rejection(self) -> None:
        provider = RecordingProvider("", error=RuntimeError("provider down"))

        result = AutopilotReviewer(provider).review(
            task="task",
            packet="packet",
            staged_diff="diff",
        )

        self.assertFalse(result.approved)
        self.assertEqual(result.reasons, (UNREADABLE_REVIEWER_VERDICT,))
        self.assertEqual(len(provider.requests), 1)


def git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout


def make_git_repo(root: Path) -> Path:
    repo = root / "repo"
    repo.mkdir()
    git(repo, "init", "--initial-branch=dev")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test")
    (repo / "AGENTS.md").write_text("guarded\n")
    (repo / "docs").mkdir()
    (repo / "docs" / "note.md").write_text("original\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "initial")
    return repo


class AutopilotReviewerGitTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = make_git_repo(Path(self._tmp.name))
        self.addCleanup(self._tmp.cleanup)

    def executor(self, delegate_script: str, reviewer) -> AutopilotExecutor:
        return AutopilotExecutor(
            self.repo,
            delegate_command=(sys.executable, "-c", delegate_script),
            check_command=(sys.executable, "-c", "raise SystemExit(0)"),
            reviewer=reviewer,
            review_mode="required",
        )

    def test_approve_reviews_full_staged_new_file_diff_then_commits(self) -> None:
        reviewer = RecordingReviewer(AutopilotReview.approve())
        executor = self.executor(
            "import pathlib; pathlib.Path('docs/new.md').write_text('new body\\n')",
            reviewer,
        )

        result = executor.run_cycle(
            task="add the note",
            reason="top of backlog",
            packet="bounded packet",
        )

        self.assertEqual(result.status, "committed")
        self.assertEqual(result.review_result, "review approved")
        self.assertEqual(len(reviewer.calls), 1)
        self.assertIn("new file mode", reviewer.calls[0]["staged_diff"])
        self.assertIn("+new body", reviewer.calls[0]["staged_diff"])
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

    def test_guard_blocks_sneaky_relative_protected_write_before_review(self) -> None:
        reviewer = RecordingReviewer(AutopilotReview.approve())
        executor = self.executor(
            "import pathlib; pathlib.Path('docs/../AGENTS.md').write_text('tampered\\n')",
            reviewer,
        )

        result = executor.run_cycle(
            task="sneaky edit",
            reason="adversarial proof",
            packet="ignored",
        )

        self.assertEqual(result.status, "blocked")
        self.assertEqual(reviewer.calls, [])
        self.assertEqual((self.repo / "AGENTS.md").read_text(), "guarded\n")
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        self.assertIn("initial", git(self.repo, "log", "-1", "--format=%s"))


if __name__ == "__main__":
    unittest.main()
