from __future__ import annotations

from pathlib import Path

from .config import WorkerPathPolicy
from .models import WorkerAccessMode, WorkerRequest
from .subprocess_worker import (
    ExecutableFinder,
    ProcessRunner,
    SubprocessWorker,
    json_result_text,
    run_process,
    truncate_text,
    worker_prompt,
)


class ClaudeCliWorker(SubprocessWorker):
    name = "claude"
    description = "Anthropic Claude Code CLI worker using the local authenticated session."

    def __init__(
        self,
        *,
        command: tuple[str, ...],
        path_policy: WorkerPathPolicy,
        output_limit: int,
        max_turns: int,
        runner: ProcessRunner = run_process,
        executable_finder: ExecutableFinder,
    ) -> None:
        super().__init__(
            command=command,
            path_policy=path_policy,
            output_limit=output_limit,
            runner=runner,
            executable_finder=executable_finder,
            authentication_command=(*command, "auth", "status") if command else None,
        )
        self.max_turns = max_turns

    def build_command(self, request: WorkerRequest, cwd: Path) -> tuple[str, ...]:
        permission_mode = (
            "plan"
            if request.access_mode == WorkerAccessMode.INSPECT
            else "acceptEdits"
        )
        tools = (
            "Read,Glob,Grep"
            if request.access_mode == WorkerAccessMode.INSPECT
            else "Read,Glob,Grep,Edit,Write"
        )
        return (
            *self.command,
            "--print",
            "--output-format",
            "json",
            "--max-turns",
            str(self.max_turns),
            "--permission-mode",
            permission_mode,
            "--tools",
            tools,
            "--strict-mcp-config",
            "--mcp-config",
            '{"mcpServers":{}}',
            "--no-session-persistence",
            "--no-chrome",
            "--disable-slash-commands",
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
        summary = json_result_text(stdout, keys=("result", "structured_output"))
        if summary:
            return truncate_text(summary, 2_000)
        return super().summary_from_output(stdout, stderr)
