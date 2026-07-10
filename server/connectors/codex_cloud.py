from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass, field
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .services import ActionParameter, ServiceAction, ServiceRequest, ServiceResult

OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"
OPENAI_MODELS_URL = "https://api.openai.com/v1/models"
# `codex-mini-latest` is a restricted model most keys cannot access (it 404s),
# which made every Codex call fail. Default to a broadly available chat model and
# let it be overridden via env or per-request/credential model.
DEFAULT_CODEX_MODEL = os.environ.get("CODEX_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"

CODEX_ACTIONS: tuple[ServiceAction, ...] = (
    ServiceAction(
        name="ask_code",
        description="Ask Codex a coding question and get an immediate answer.",
        requires_approval=False,
        risk_level="read",
        policy_status="allowed",
        parameters=(
            ActionParameter("prompt", "string", True, "Coding question for Codex."),
            ActionParameter("model", "string", False, "Optional Codex model override."),
        ),
    ),
    ServiceAction(
        name="submit_task",
        description="Submit a coding task to Codex for full implementation.",
        requires_approval=True,
        risk_level="write",
        policy_status="allowed",
        parameters=(
            ActionParameter(
                "task",
                "string",
                True,
                "Concrete coding implementation task.",
            ),
            ActionParameter(
                "context",
                "string",
                False,
                "Optional repository or project context.",
            ),
            ActionParameter("model", "string", False, "Optional Codex model override."),
        ),
    ),
    ServiceAction(
        name="check_key",
        description="Check whether the stored OpenAI key is live (free API probe).",
        requires_approval=False,
        risk_level="read",
        policy_status="allowed",
    ),
)


@dataclass(frozen=True)
class CodexCloudConnector:
    name: str = "codex_cloud"
    actions: tuple[ServiceAction, ...] = field(default_factory=lambda: CODEX_ACTIONS)

    def run(self, request: ServiceRequest) -> ServiceResult:
        api_key = _resolve_api_key(request)
        if not api_key:
            return ServiceResult(
                summary=(
                    "Codex Cloud is not configured. Connect your OpenAI account "
                    "and provide your API key to use Codex."
                ),
                data={"configured": False},
            )

        if request.action_name == "ask_code":
            return _ask_code(request, api_key)

        if request.action_name == "submit_task":
            return _submit_task(request, api_key)

        if request.action_name == "check_key":
            return _check_key(api_key)

        return ServiceResult(
            summary=f"Unknown Codex action: {request.action_name}.",
            data={"error": True},
        )


def _resolve_api_key(request: ServiceRequest) -> str:
    # Credentials are injected by the runtime from encrypted storage.
    # Never read from request.parameters (user input) or env vars.
    return request.credentials.get("key", "").strip()


def _model(request: ServiceRequest) -> str:
    model = str(request.parameters.get("model") or request.credentials.get("model", "")).strip()
    return model or DEFAULT_CODEX_MODEL


def _check_key(api_key: str) -> ServiceResult:
    try:
        request = Request(
            OPENAI_MODELS_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            method="GET",
        )
        with urlopen(request, timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8"))

        model_data = payload.get("data", []) if isinstance(payload, dict) else []
        models = len(model_data) if isinstance(model_data, list) else 0

        return ServiceResult(
            summary="Codex key is live.",
            data={"ok": True, "status": 200, "models": models},
        )
    except HTTPError as exc:
        if exc.code in (401, 403):
            return ServiceResult(
                summary=(
                    f"Codex key check failed: HTTP {exc.code}. "
                    "The stored key was rejected."
                ),
                data={"ok": False, "status": exc.code},
            )

        return ServiceResult(
            summary=f"Codex key check failed: HTTP {exc.code}.",
            data={"ok": False, "status": exc.code},
        )
    except URLError as exc:
        return ServiceResult(
            summary="Codex key check failed: network error. Could not reach OpenAI.",
            data={"ok": False, "status": None, "detail": str(exc.reason)},
        )
    except Exception as exc:
        return ServiceResult(
            summary=f"Codex key check failed: {exc}",
            data={"ok": False, "status": None},
        )


def _ask_code(request: ServiceRequest, api_key: str) -> ServiceResult:
    prompt = str(
        request.parameters.get("prompt")
        or request.parameters.get("question")
        or request.parameters.get("text")
        or ""
    ).strip()
    if not prompt:
        return ServiceResult(
            summary="Codex ask_code: no prompt provided.",
            data={"error": True},
        )

    model = _model(request)
    messages = [
        {
            "role": "system",
            "content": (
                "You are Codex, a precise coding assistant. "
                "Answer concisely and accurately. "
                "Prefer code over prose. Keep explanations short."
            ),
        },
        {"role": "user", "content": prompt},
    ]

    try:
        data = _chat_completion(api_key, model, messages, max_tokens=2048)
        answer = data["choices"][0]["message"]["content"].strip()
        return ServiceResult(
            summary=answer[:300] + ("…" if len(answer) > 300 else ""),
            data={"answer": answer, "model": model},
        )
    except Exception as exc:
        return ServiceResult(
            summary=f"Codex ask_code failed: {exc}",
            data={"error": True},
        )


def _submit_task(request: ServiceRequest, api_key: str) -> ServiceResult:
    task = str(
        request.parameters.get("task")
        or request.parameters.get("description")
        or request.parameters.get("text")
        or ""
    ).strip()
    if not task:
        return ServiceResult(
            summary="Codex submit_task: no task description provided.",
            data={"error": True},
        )

    context = str(request.parameters.get("context") or "").strip()
    user_content = f"{task}\n\nContext:\n{context}" if context else task

    model = _model(request)
    messages = [
        {
            "role": "system",
            "content": (
                "You are Codex, a cloud coding agent. "
                "Execute the given coding task completely. "
                "Provide working implementation, file names, and a brief explanation. "
                "Be precise. Do not skip steps."
            ),
        },
        {"role": "user", "content": user_content},
    ]

    try:
        data = _chat_completion(api_key, model, messages, max_tokens=4096)
        result = data["choices"][0]["message"]["content"].strip()
        short = result[:200] + ("…" if len(result) > 200 else "")
        return ServiceResult(
            summary=f"Codex task done: {short}",
            data={"result": result, "model": model, "task": task},
        )
    except Exception as exc:
        return ServiceResult(
            summary=f"Codex submit_task failed: {exc}",
            data={"error": True},
        )


def _chat_completion(
    api_key: str,
    model: str,
    messages: list[dict],
    max_tokens: int = 2048,
) -> dict:
    payload = json.dumps(
        {"model": model, "messages": messages, "max_tokens": max_tokens}
    ).encode()
    req = Request(
        OPENAI_CHAT_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=60) as response:
            return json.loads(response.read())
    except HTTPError as exc:
        body = exc.read().decode(errors="replace")
        raise RuntimeError(f"OpenAI HTTP {exc.code}: {body[:200]}") from exc
    except URLError as exc:
        raise RuntimeError(f"Network error: {exc.reason}") from exc


def transcribe_audio_bytes(audio_bytes: bytes, filename: str, api_key: str) -> str:
    """Transcribe audio via OpenAI Whisper. Returns the transcript text."""
    boundary = uuid.uuid4().hex
    lowered = filename.lower()
    if lowered.endswith(".webm"):
        content_type = "audio/webm"
    elif lowered.endswith(".m4a") or lowered.endswith(".mp4"):
        # The mobile app records m4a; Whisper reads the filename extension but
        # send a matching content type instead of mislabeling it as wav.
        content_type = "audio/mp4"
    else:
        content_type = "audio/wav"

    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="model"\r\n\r\n'
        f"whisper-1\r\n"
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode() + audio_bytes + f"\r\n--{boundary}--\r\n".encode()

    req = Request(
        "https://api.openai.com/v1/audio/transcriptions",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=30) as response:
            data = json.loads(response.read())
            return data.get("text", "").strip()
    except HTTPError as exc:
        body_str = exc.read().decode(errors="replace")
        raise RuntimeError(f"Whisper HTTP {exc.code}: {body_str[:200]}") from exc
    except URLError as exc:
        raise RuntimeError(f"Whisper network error: {exc.reason}") from exc
