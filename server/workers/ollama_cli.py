from __future__ import annotations

from pathlib import Path

from .config import WorkerPathPolicy
from .models import WorkerAccessMode, WorkerAvailability, WorkerRequest
from .subprocess_worker import (
    ExecutableFinder,
    ProcessRunner,
    SubprocessWorker,
    run_process,
    worker_prompt,
)


class OllamaCliWorker(SubprocessWorker):
    name = "ollama"
    description = "Optional local Ollama coding worker for inspect-only tasks."

    def __init__(
        self,
        *,
        command: tuple[str, ...],
        model: str,
        path_policy: WorkerPathPolicy,
        output_limit: int,
        runner: ProcessRunner = run_process,
        executable_finder: ExecutableFinder,
    ) -> None:
        effective_command = command or (("ollama",) if model else ())
        super().__init__(
            command=effective_command,
            path_policy=path_policy,
            output_limit=output_limit,
            runner=runner,
            executable_finder=executable_finder,
        )
        self.wrapper_command = command
        self.model = model

    def availability(self) -> WorkerAvailability:
        if not self.wrapper_command and not self.model:
            return WorkerAvailability(
                worker=self.name,
                available=False,
                installed=False,
                authenticated=None,
                detail=(
                    "configure BLOB_OLLAMA_WORKER_MODEL or "
                    "BLOB_OLLAMA_WORKER_COMMAND"
                ),
            )
        return super().availability()

    def supports_mode(self, mode: WorkerAccessMode) -> bool:
        return mode == WorkerAccessMode.INSPECT

    def unsupported_mode_detail(self, mode: WorkerAccessMode) -> str:
        return (
            "Ollama worker is inspect-only; plain model output is not evidence "
            "that files were edited or a workflow executed"
        )

    def build_command(self, request: WorkerRequest, cwd: Path) -> tuple[str, ...]:
        prompt = worker_prompt(request, cwd)
        if self.wrapper_command:
            return (*self.wrapper_command, prompt)
        return (*self.command, "--nowordwrap", "run", self.model, prompt)

    def command_display(
        self,
        request: WorkerRequest,
        cwd: Path,
    ) -> tuple[str, ...]:
        command = self.build_command(request, cwd)
        return (*command[:-1], "<task>")
