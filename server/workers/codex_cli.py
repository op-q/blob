from __future__ import annotations

import json
from pathlib import Path

from .config import WorkerPathPolicy
from .models import WorkerAccessMode, WorkerRequest
from .subprocess_worker import (
    ExecutableFinder,
    ProcessRunner,
    SubprocessWorker,
    run_process,
    truncate_text,
    worker_prompt,
)


class CodexCliWorker(SubprocessWorker):
    name = "codex"
    description = "OpenAI Codex CLI worker using the local authenticated session."

    def __init__(
        self,
        *,
        command: tuple[str, ...],
        path_policy: WorkerPathPolicy,
        output_limit: int,
        runner: ProcessRunner = run_process,
        executable_finder: ExecutableFinder,
    ) -> None:
        super().__init__(
            command=command,
            path_policy=path_policy,
            output_limit=output_limit,
            runner=runner,
            executable_finder=executable_finder,
            authentication_command=(*command, "login", "status") if command else None,
        )

    def build_command(self, request: WorkerRequest, cwd: Path) -> tuple[str, ...]:
        sandbox = (
            "read-only"
            if request.access_mode == WorkerAccessMode.INSPECT
            else "workspace-write"
        )
        return (
            *self.command,
            "--ask-for-approval",
            "never",
            "-c",
            'web_search="disabled"',
            "exec",
            "--sandbox",
            sandbox,
            "--cd",
            str(cwd),
            "--ephemeral",
            "--ignore-user-config",
            "--color",
            "never",
            "--json",
            "--skip-git-repo-check",
            worker_prompt(request, cwd),
        )

    def command_display(
        self,
        request: WorkerRequest,
        cwd: Path,
    ) -> tuple[str, ...]:
        command = self.build_command(request, cwd)
        return (*command[:-1], "<task>")

    def summary_from_output(self, stdout: str, stderr: str) -> str:
        summary = ""
        for line in stdout.splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(event, dict):
                continue
            item = event.get("item")
            if not isinstance(item, dict):
                continue
            if item.get("type") != "agent_message":
                continue
            text = item.get("text")
            if isinstance(text, str) and text.strip():
                summary = text.strip()
        if summary:
            return truncate_text(summary, 2_000)
        return super().summary_from_output(stdout, stderr)
