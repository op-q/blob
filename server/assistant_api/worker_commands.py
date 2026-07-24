from __future__ import annotations

import shlex
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from server.storage import WorkerRepository, WorkerRunRecord
from server.workers import (
    WorkerAccessMode,
    WorkerConfig,
    WorkerRegistry,
    WorkerRequest,
    WorkerResult,
    WorkerStatus,
)
from server.workers.config import WorkerPathError, WorkerPathPolicy

from .session import AssistantResponse, FaceState


@dataclass
class WorkerCommandHandler:
    config: WorkerConfig
    registry: WorkerRegistry
    repository: WorkerRepository | None = None
    user_id: str | None = None
    pending_approvals: dict[str, WorkerRequest] = field(default_factory=dict)

    def respond(self, text: str, command: str) -> AssistantResponse | None:
        if command in {"/workers", "/worker status", "/workers status"}:
            return self.status_response()
        if command in {"/worker runs", "/workers runs"}:
            return self.runs_response()
        if command.startswith("/worker run "):
            return self.run_detail_response(text[len("/worker run ") :].strip())
        if command in {"/worker", "/worker help"}:
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Workers",
                speech="Pick a worker, access mode, approved path, and task.",
                content=worker_command_help(),
            )
        if command.startswith("/worker "):
            return self.start_from_command(text)
        return None

    def respond_to_approval(
        self,
        text: str,
        command: str,
    ) -> AssistantResponse | None:
        approval_id = approval_id_from_command(text, command)
        if approval_id is None or approval_id not in self.pending_approvals:
            return None
        request = self.pending_approvals.pop(approval_id)
        return self.execute(request)

    def status_response(self) -> AssistantResponse:
        lines = [
            f"Operating mode: {self.config.blob_mode}",
            f"Default worker: {self.config.default_worker}",
            f"Default access: {self.config.default_access_mode.value}",
        ]
        if self.config.allowed_roots:
            lines.append(
                "Approved roots: "
                + ", ".join(str(root) for root in self.config.allowed_roots)
            )
        else:
            lines.append(
                "Approved roots: none; worker requests fail closed until "
                "BLOB_ALLOWED_ROOTS is configured"
            )
        if self.config.allowed_root_errors:
            lines.append(
                "Rejected root configuration: "
                + "; ".join(self.config.allowed_root_errors)
            )
        for availability in self.registry.availability():
            state = "ready" if availability.available else "unavailable"
            lines.append(
                f"{availability.worker}: {state} — {availability.detail}"
            )
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Workers",
            speech="Worker shelf checked. The fences are still attached.",
            content="\n".join(lines),
        )

    def start_from_command(self, text: str) -> AssistantResponse:
        parsed = parse_worker_command(text)
        if isinstance(parsed, str):
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Worker request",
                speech=parsed,
                content=worker_command_help(),
            )
        worker_name, access_mode, raw_path, task = parsed
        policy = WorkerPathPolicy(self.config.allowed_roots)
        try:
            working_directory = policy.resolve_working_directory(raw_path)
        except WorkerPathError as error:
            request = WorkerRequest(
                task=task,
                working_directory=Path(raw_path),
                access_mode=access_mode,
                timeout_seconds=self.config.timeout_seconds,
                requested_worker=worker_name,
            )
            result = immediate_result(
                worker_name,
                WorkerStatus.BLOCKED,
                str(error),
            )
            return self.result_response(request, result)

        request = WorkerRequest(
            task=task,
            working_directory=working_directory,
            access_mode=access_mode,
            timeout_seconds=self.config.timeout_seconds,
            requested_worker=worker_name,
        )
        if self.registry.get(worker_name) is None:
            result = immediate_result(
                worker_name,
                WorkerStatus.UNAVAILABLE,
                f'Unknown worker "{worker_name}". Available names: '
                + ", ".join(self.registry.names()),
            )
            return self.result_response(request, result, persist=False)

        if self.approval_required(access_mode):
            approval_id = str(uuid4())
            self.pending_approvals[approval_id] = request
            return AssistantResponse(
                face_state=FaceState.WAITING_FOR_APPROVAL,
                caption="Worker approval",
                speech=(
                    f"{worker_name} would get {access_mode.value} access to "
                    f"{working_directory}. I have not started it."
                ),
                content=(
                    f"Task: {task}\n"
                    f"Timeout: {request.timeout_seconds}s\n"
                    f"Approve: /approve {approval_id}"
                ),
            )
        return self.execute(request)

    def approval_required(self, access_mode: WorkerAccessMode) -> bool:
        if access_mode == WorkerAccessMode.EDIT:
            return self.config.require_approval_for_writes
        if access_mode == WorkerAccessMode.EXECUTE:
            return self.config.require_approval_for_execution
        return False

    def execute(self, request: WorkerRequest) -> AssistantResponse:
        worker = self.registry.select(request.requested_worker)
        if worker is None:
            result = immediate_result(
                request.requested_worker or self.config.default_worker,
                WorkerStatus.UNAVAILABLE,
                "Requested worker is not registered.",
            )
            return self.result_response(request, result, persist=False)
        result = worker.run(request)
        return self.result_response(request, result)

    def result_response(
        self,
        request: WorkerRequest,
        result: WorkerResult,
        *,
        persist: bool = True,
    ) -> AssistantResponse:
        record = self.persist(request, result) if persist else None
        lines = [
            f"Worker: {result.worker}",
            f"Status: {result.status.value}",
            f"Access: {request.access_mode.value}",
            f"Directory: {request.working_directory}",
            f"Exit code: {result.exit_code if result.exit_code is not None else 'none'}",
            f"Started: {result.started_at.isoformat()}",
            f"Finished: {result.finished_at.isoformat()}",
            f"Summary: {result.summary}",
        ]
        if record is not None:
            lines.insert(0, f"Run ID: {record.id}")
        if result.files_changed:
            lines.append("Files changed: " + ", ".join(result.files_changed))
        else:
            lines.append("Files changed: none detected")
        if result.stderr:
            lines.append("Error detail:\n" + result.stderr)
        if result.stdout:
            lines.append("Output:\n" + result.stdout)

        if result.status == WorkerStatus.SUCCEEDED:
            face_state = FaceState.DONE
            caption = "Worker finished"
            speech = "Worker came back with a real result. Tiny receipt attached."
        elif result.status == WorkerStatus.BLOCKED:
            face_state = FaceState.CONCERNED
            caption = "Worker blocked"
            speech = "Nope. That stayed behind the fence."
        else:
            face_state = FaceState.ERROR
            caption = "Worker failed"
            speech = "That worker did not complete. I kept the evidence instead."
        return AssistantResponse(
            face_state=face_state,
            caption=caption,
            speech=speech,
            content="\n".join(lines),
        )

    def persist(
        self,
        request: WorkerRequest,
        result: WorkerResult,
    ) -> WorkerRunRecord | None:
        if self.repository is None or self.user_id is None:
            return None
        return self.repository.create_run(
            user_id=self.user_id,
            request=request,
            result=result,
        )

    def runs_response(self) -> AssistantResponse:
        if self.repository is None or self.user_id is None:
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Worker runs",
                speech="Durable worker history is unavailable in this runtime.",
            )
        records = self.repository.list_runs(self.user_id)
        if not records:
            content = "No worker runs recorded."
        else:
            content = "\n".join(
                f"{record.id} | {record.worker} | {record.access_mode} | "
                f"{record.status} | {record.summary}"
                for record in records
            )
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Worker runs",
            speech="Pulled the worker receipts out of the pile.",
            content=content,
        )

    def run_detail_response(self, run_id: str) -> AssistantResponse:
        if self.repository is None or self.user_id is None:
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Worker run",
                speech="Durable worker history is unavailable in this runtime.",
            )
        record = self.repository.get_run(run_id, user_id=self.user_id)
        if record is None:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Worker run",
                speech=f'No worker run matched "{run_id}".',
            )
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Worker run",
            speech="One worker receipt, dusted off.",
            content=format_worker_run(record),
        )


def parse_worker_command(
    text: str,
) -> tuple[str, WorkerAccessMode, str, str] | str:
    try:
        parts = shlex.split(text)
    except ValueError:
        return "Worker request has unmatched quotes."
    if len(parts) < 5:
        return "Worker request needs a worker, mode, absolute path, and task."
    worker_name = parts[1].strip().lower()
    try:
        access_mode = WorkerAccessMode(parts[2].strip().lower())
    except ValueError:
        return "Worker mode must be inspect, edit, or execute."
    path = parts[3].strip()
    task = " ".join(parts[4:]).strip()
    if not task:
        return "Worker task cannot be empty."
    return worker_name, access_mode, path, task


def approval_id_from_command(text: str, command: str) -> str | None:
    for prefix in ("/approve ", "approve "):
        if command.startswith(prefix):
            return text[len(prefix) :].strip()
    return None


def immediate_result(
    worker: str,
    status: WorkerStatus,
    summary: str,
) -> WorkerResult:
    now = datetime.now(UTC)
    return WorkerResult(
        worker=worker,
        status=status,
        summary=summary,
        stdout="",
        stderr="",
        exit_code=None,
        files_changed=(),
        command_display=(),
        started_at=now,
        finished_at=now,
    )


def worker_command_help() -> str:
    return "\n".join(
        (
            "/workers",
            "/worker status",
            "/worker codex inspect /absolute/repo explain the architecture",
            "/worker claude inspect /absolute/repo review the design",
            "/worker codex edit /absolute/repo implement the approved task",
            "/worker runs",
            "/worker run <id>",
        )
    )


def format_worker_run(record: WorkerRunRecord) -> str:
    lines = [
        f"Run ID: {record.id}",
        f"Worker: {record.worker}",
        f"Status: {record.status}",
        f"Access: {record.access_mode}",
        f"Directory: {record.working_directory}",
        f"Task: {record.task}",
        f"Started: {record.started_at}",
        f"Finished: {record.finished_at}",
        f"Exit code: {record.exit_code if record.exit_code is not None else 'none'}",
        f"Summary: {record.summary}",
        "Files changed: "
        + (", ".join(record.files_changed) if record.files_changed else "none"),
        "Command: " + " ".join(record.command_display),
    ]
    if record.validation_result:
        lines.append("Validation: " + record.validation_result)
    if record.error_detail:
        lines.append("Error detail:\n" + record.error_detail)
    if record.stdout:
        lines.append("Output:\n" + record.stdout)
    return "\n".join(lines)
