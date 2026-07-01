from __future__ import annotations

import os
import sys
import time
import uuid
from dataclasses import dataclass
from hashlib import sha256
from typing import Any

# Imported at module level so FastAPI can resolve the `Request` annotation on
# route handlers. With `from __future__ import annotations`, annotations are
# strings resolved against module globals, so a function-local import is invisible
# to FastAPI and the param is misread as a query field. FastAPI stays optional:
# if it is not installed, the annotation falls back to Any and `create_fastapi_app`
# still raises the friendly install error before any route is defined.
try:
    from fastapi import Request
except ModuleNotFoundError:  # pragma: no cover - exercised only without FastAPI
    Request = Any  # type: ignore[assignment, misc]

from .app import ApiApplication, create_app
from .live import LiveServerEvent
from .security import (
    ApiSecuritySettings,
    install_api_security,
    websocket_origin_allowed,
)
from .session import TerminalMessage

SPEECH_AUDIO_TTL_SECONDS = 10 * 60


@dataclass(frozen=True)
class SpeechAudioCacheEntry:
    audio_bytes: bytes
    mime_type: str
    created_at: float


def create_fastapi_app(application: ApiApplication | None = None) -> Any:
    try:
        from fastapi import FastAPI, Response, WebSocket, WebSocketDisconnect
    except ModuleNotFoundError as error:
        raise RuntimeError(
            "FastAPI is not installed. Run `python3 -m pip install -e .` first."
        ) from error

    if application is None:
        from .bootstrap import build_runtime_from_environment

        application = create_app(runtime_factory=build_runtime_from_environment)

    fastapi_app = FastAPI(title="Blob Assistant API")
    fastapi_app.state.blob_application = application
    security_settings = ApiSecuritySettings.from_environment()
    install_api_security(fastapi_app, security_settings)
    speech_audio_cache: dict[str, SpeechAudioCacheEntry] = {}

    @fastapi_app.get("/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "name": application.name,
            "reasoning_provider": reasoning_provider_status(),
            "elevenlabs_configured": bool(
                os.environ.get("ELEVENLABS_API_KEY", "").strip()
                and os.environ.get("ELEVENLABS_VOICE_ID", "").strip()
            ),
            "elevenlabs_key_fingerprint": fingerprint_env_value("ELEVENLABS_API_KEY"),
            "elevenlabs_voice_fingerprint": fingerprint_env_value("ELEVENLABS_VOICE_ID"),
        }

    @fastapi_app.post("/v1/sessions")
    def create_live_session() -> dict[str, object]:
        session = application.live_sessions.create()
        return {
            "session_id": session.id,
            "events": events_to_dicts(session.opening_events()),
        }

    @fastapi_app.get("/v1/connectors")
    def list_connectors() -> dict[str, object]:
        return {
            "connectors": application.runtime.connector_statuses(),
        }

    @fastapi_app.get("/v1/components")
    def list_components() -> dict[str, object]:
        return {
            "components": [
                component_to_dict(component)
                for component in application.runtime.component_definitions()
            ],
        }

    @fastapi_app.get("/v1/task")
    def get_current_task() -> dict[str, object]:
        task = application.runtime.current_task()
        component = application.runtime.current_task_component()
        return {
            "task": task_to_dict(
                task,
                application.runtime.current_task_run_entries(),
            ),
            "component": component_to_dict(component) if component is not None else None,
        }

    @fastapi_app.post("/v1/connectors/{connector_name}/connect")
    async def connect_connector(connector_name: str, request: Request) -> dict[str, object]:
        from fastapi import HTTPException

        _require_auth_if_configured(request)

        try:
            body = await request.json()
        except Exception:
            body = {}
        raw_key = str((body or {}).get("key") or "").strip() or None
        response = application.runtime.respond_to_connector_connection_change(
            connector_name,
            status="connected",
            raw_credential=raw_key,
        )
        final_status = application.runtime.connector_status_for(connector_name)
        if final_status != "connected":
            # The runtime declined to connect (not approved, unknown connector,
            # or the key could not be stored). Surface the reason as an HTTP error
            # instead of a misleading 200.
            detail = response.speech or "Could not connect."
            code = 403 if "not approved" in detail.lower() else 400
            raise HTTPException(status_code=code, detail=detail)
        return {
            "connector": connector_name,
            "status": final_status,
            "response": assistant_response_to_dict(response),
        }

    @fastapi_app.post("/v1/connectors/{connector_name}/disconnect")
    def disconnect_connector(connector_name: str) -> dict[str, object]:
        response = application.runtime.respond_to_connector_connection_change(
            connector_name,
            status="not_connected",
        )
        return {
            "connector": connector_name,
            "status": application.runtime.connector_status_for(connector_name),
            "response": assistant_response_to_dict(response),
        }

    @fastapi_app.post("/v1/message")
    async def send_message(body: dict[str, Any]) -> dict[str, object]:
        text = str(body.get("text") or "").strip()
        if not text:
            from fastapi import HTTPException
            raise HTTPException(status_code=400, detail="text is required")
        message = TerminalMessage(text=text)
        response = application.runtime.respond(message)
        return attach_speech_audio(
            assistant_response_to_dict(response),
            application.runtime,
            speech_audio_cache,
        )

    @fastapi_app.get("/v1/audio/replies/{audio_id}")
    def get_speech_audio(audio_id: str) -> Any:
        from fastapi import HTTPException

        cleanup_speech_audio_cache(speech_audio_cache)
        entry = speech_audio_cache.get(audio_id)
        if entry is None:
            raise HTTPException(status_code=404, detail="Speech audio expired or not found.")
        return Response(
            content=entry.audio_bytes,
            media_type=entry.mime_type,
            headers={"Cache-Control": "no-store"},
        )

    @fastapi_app.post("/v1/audio/message")
    async def audio_message(request: Request) -> dict[str, object]:
        form = await request.form()
        audio_file = form.get("audio")
        if audio_file is None:
            from fastapi import HTTPException
            raise HTTPException(status_code=400, detail="audio field required")

        # Use the user's Codex Cloud API key for transcription (Whisper).
        # Falls back to server env var only if set (useful for self-hosted setups).
        creds = application.runtime.connector_credentials("codex_cloud")
        import os
        api_key = creds.get("key", "") or os.environ.get("OPENAI_API_KEY", "").strip()

        if not api_key:
            return attach_speech_audio(
                {
                    "error": "No OpenAI key available for transcription",
                    "transcript": "",
                    "face_state": "concerned",
                    "caption": "Not connected",
                    "speech": (
                        "Connect your OpenAI account first. Tap connect and paste "
                        "the key in the web form; I do not take keys in chat."
                    ),
                },
                application.runtime,
                speech_audio_cache,
            )

        audio_bytes = await audio_file.read()
        filename = getattr(audio_file, "filename", None) or "audio.webm"

        try:
            from server.connectors.codex_cloud import transcribe_audio_bytes
            transcript = transcribe_audio_bytes(audio_bytes, filename, api_key)
        except Exception as exc:
            return attach_speech_audio(
                {
                    "error": f"Transcription failed: {exc}",
                    "transcript": "",
                    "face_state": "error",
                    "caption": "Transcription failed",
                    "speech": "I couldn't hear that clearly. Try again.",
                },
                application.runtime,
                speech_audio_cache,
            )

        if not transcript:
            return attach_speech_audio(
                {
                    "transcript": "",
                    "face_state": "confused",
                    "caption": "Nothing heard",
                    "speech": "I didn't catch anything. Try speaking a bit louder.",
                },
                application.runtime,
                speech_audio_cache,
            )

        message = TerminalMessage(text=transcript)
        response = application.runtime.respond(message)
        result = assistant_response_to_dict(response)
        result["transcript"] = transcript
        return attach_speech_audio(result, application.runtime, speech_audio_cache)

    @fastapi_app.websocket("/v1/sessions/{session_id}/stream")
    async def live_session_stream(websocket: WebSocket, session_id: str) -> None:
        session = application.live_sessions.get(session_id)
        origin = websocket.headers.get("origin")
        if not websocket_origin_allowed(
            origin,
            security_settings.allowed_origins,
        ):
            print(
                "Rejected live WebSocket origin "
                f"{origin!r}; allowed={security_settings.allowed_origins!r}",
                file=sys.stderr,
            )
            await websocket.close(code=1008)
            return

        await websocket.accept()

        if session is None:
            await websocket.send_json(
                LiveServerEvent(
                    "error",
                    {
                        "code": "session_not_found",
                        "message": f'No live session exists for "{session_id}".',
                        "session_id": session_id,
                    },
                ).to_dict()
            )
            await websocket.close(code=1008)
            return

        for event in session.status_events():
            await websocket.send_json(event.to_dict())

        while True:
            try:
                raw_event = await websocket.receive_json()
            except WebSocketDisconnect:
                return

            if not isinstance(raw_event, dict):
                events = [
                    LiveServerEvent(
                        "error",
                        {
                            "code": "invalid_event",
                            "message": "Live stream events must be JSON objects.",
                            "session_id": session_id,
                        },
                    )
                ]
            else:
                events = session.handle_client_event(raw_event)

            for event in events:
                await websocket.send_json(event.to_dict())

    return fastapi_app


def events_to_dicts(events: list[LiveServerEvent]) -> list[dict[str, object]]:
    return [event.to_dict() for event in events]


def assistant_response_to_dict(response: Any) -> dict[str, object]:
    payload = {
        "face_state": response.face_state.value,
        "caption": response.caption,
        "speech": response.speech,
        "content": getattr(response, "content", None),
        "user_id": response.user_id,
        "session_id": response.session_id,
        "needs_connect": getattr(response, "needs_connect", None),
        "current_project": getattr(response, "current_project", None),
    }
    add_visual_response_fields(payload, response)
    return payload


def add_visual_response_fields(payload: dict[str, object], response: Any) -> None:
    optional_fields = (
        "energy",
        "prop",
        "face_variant",
        "face_intensity",
    )
    for field_name in optional_fields:
        value = getattr(response, field_name, None)
        if value is not None:
            payload[field_name] = value


def attach_speech_audio(
    payload: dict[str, object],
    runtime: Any,
    speech_audio_cache: dict[str, SpeechAudioCacheEntry],
) -> dict[str, object]:
    speech = str(payload.get("speech") or "").strip()
    if not speech:
        return payload

    payload["speech_audio"] = synthesize_speech_audio(
        runtime,
        speech,
        speech_audio_cache,
    )
    return payload


def synthesize_speech_audio(
    runtime: Any,
    speech: str,
    speech_audio_cache: dict[str, SpeechAudioCacheEntry],
) -> dict[str, object]:
    from server.connectors.services import ServiceRequest

    execution = runtime.execute_connector(
        ServiceRequest(
            service_name="elevenlabs",
            action_name="synthesize_speech",
            parameters={"text": speech},
        )
    )
    if not execution.decision.allowed:
        status = execution.decision.status.value
        data: dict[str, object] = {
            "status": status,
            "provider": "elevenlabs",
            "summary": execution.decision.reason,
        }
        print(
            f"ElevenLabs speech audio unavailable: {status} "
            f"({execution.decision.reason})",
            file=sys.stderr,
        )
        return data

    result = execution.result
    if result is None:
        print(
            "ElevenLabs speech audio unavailable: no result",
            file=sys.stderr,
        )
        return {
            "status": "failed",
            "provider": "elevenlabs",
            "summary": "elevenlabs did not return a result.",
        }

    audio_bytes = result.data.get("audio_bytes")
    if result.ok and isinstance(audio_bytes, bytes) and audio_bytes:
        mime_type = str(result.data.get("mime_type") or "audio/mpeg")
        audio_id = cache_speech_audio(speech_audio_cache, audio_bytes, mime_type)
        print(
            "ElevenLabs speech audio ready: "
            f"key={result.data.get('api_key_fingerprint', '')} "
            f"voice={result.data.get('voice_fingerprint', '')} "
            f"model={result.data.get('model_id', '')} "
            f"bytes={len(audio_bytes)}",
            file=sys.stderr,
        )
        return {
            "status": "ready",
            "provider": "elevenlabs",
            "url": f"/v1/audio/replies/{audio_id}",
            "mime_type": mime_type,
            "expires_in_seconds": SPEECH_AUDIO_TTL_SECONDS,
            "model_id": str(result.data.get("model_id") or ""),
        }

    detail = str(result.data.get("detail") or "").strip()
    detail_suffix = f" detail={detail}" if detail else ""
    print(
        f"ElevenLabs speech audio unavailable: {result.status.value} "
        f"({result.summary}) "
        f"key={result.data.get('api_key_fingerprint', '')} "
        f"voice={result.data.get('voice_fingerprint', '')}"
        f"{detail_suffix}",
        file=sys.stderr,
    )
    return {
        "status": result.status.value,
        "provider": "elevenlabs",
        "summary": result.summary,
    }


def cache_speech_audio(
    speech_audio_cache: dict[str, SpeechAudioCacheEntry],
    audio_bytes: bytes,
    mime_type: str,
) -> str:
    cleanup_speech_audio_cache(speech_audio_cache)
    audio_id = uuid.uuid4().hex
    speech_audio_cache[audio_id] = SpeechAudioCacheEntry(
        audio_bytes=audio_bytes,
        mime_type=mime_type,
        created_at=time.time(),
    )
    return audio_id


def cleanup_speech_audio_cache(
    speech_audio_cache: dict[str, SpeechAudioCacheEntry],
) -> None:
    cutoff = time.time() - SPEECH_AUDIO_TTL_SECONDS
    expired_ids = [
        audio_id
        for audio_id, entry in speech_audio_cache.items()
        if entry.created_at < cutoff
    ]
    for audio_id in expired_ids:
        del speech_audio_cache[audio_id]


def reasoning_provider_status() -> str:
    if os.environ.get("OLLAMA_MODEL", "").strip():
        return "ollama"
    if os.environ.get("OPENAI_API_KEY", "").strip():
        return "openai"
    return "offline_or_stored"


def fingerprint_env_value(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        return ""
    return sha256(value.encode("utf-8")).hexdigest()[:10]


def component_to_dict(component: Any) -> dict[str, object]:
    return {
        "id": component.id,
        "kind": component.kind.value,
        "title": component.title,
        "description": component.description,
        "status": component.status,
        "fields": component.fields,
        "actions": [
            {
                "name": action.name,
                "description": action.description,
                "requires_approval": action.requires_approval,
            }
            for action in component.actions
        ],
    }


def task_to_dict(task: Any, run_entries: list[Any]) -> dict[str, object] | None:
    if task is None:
        return None

    return {
        "id": task.id,
        "user_id": task.user_id,
        "objective": task.objective,
        "scope": task.scope,
        "status": task.status,
        "next_action": task.next_action,
        "blocker": task.blocker,
        "budget": task.budget,
        "run_log": [
            {
                "id": entry.id,
                "summary": entry.summary,
            }
            for entry in run_entries
        ],
    }


def _require_auth_if_configured(request: Any) -> None:
    """Raise HTTP 401 if Supabase is configured and the request lacks a valid session token."""
    supabase_url = os.environ.get("SUPABASE_URL", "").strip()
    supabase_key = (
        os.environ.get("SUPABASE_PUBLISHABLE_KEY")
        or os.environ.get("SUPABASE_ANON_KEY", "")
    ).strip()
    if not supabase_url or not supabase_key:
        return  # local dev — no auth configured, allow through

    from fastapi import HTTPException
    from server.auth.supabase import SupabaseAuthClient
    from server.auth.services import AuthProviderError

    auth_header = request.headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Sign in to connect a connector.")
    token = auth_header[len("Bearer "):].strip()
    try:
        SupabaseAuthClient(supabase_url, supabase_key).verify_token(token)
    except (AuthProviderError, Exception):
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")


def main() -> None:
    try:
        import uvicorn
    except ModuleNotFoundError as error:
        raise SystemExit(
            "Uvicorn is not installed. Run `python3 -m pip install -e .` first."
        ) from error

    from .bootstrap import load_dotenv

    load_dotenv()
    host = os.environ.get("ASSISTANT_API_HOST", "127.0.0.1")
    port = int(os.environ.get("ASSISTANT_API_PORT", "8000"))
    uvicorn.run(create_fastapi_app(), host=host, port=port)


if __name__ == "__main__":
    main()
