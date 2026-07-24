from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import os
import secrets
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

from server.connectors.policy import mcp_candidate_from_fields, split_csv_field
from server.autopilot import is_autopilot_start_phrase
from server.deployment import (
    operating_mode_from_environment,
    self_hosted_token_from_environment,
    self_hosted_token_is_valid,
)

from .app import ApiApplication, create_app
from .background_work import WorkRun, WorkRunEvent
from .chat_logs import ChatSessionLogger
from .live import LiveServerEvent
from .security import (
    ApiSecuritySettings,
    install_api_security,
    websocket_origin_allowed,
)
from .session import AssistantResponse, FaceState, TerminalMessage
from .scheduler import DeliveryEnvelope, run_scheduler_loop

SPEECH_AUDIO_TTL_SECONDS = 10 * 60
ACCESS_GATE_RESPONSE_SOURCE = "server-access-gate"
BACKGROUND_WORK_MARKERS = (
    "ask codex",
    "use codex",
    "tell codex",
    "send to codex",
    "run codex",
    "fix ",
    "debug ",
    "implement ",
    "refactor ",
    "review ",
    "write code",
    "write a script",
    "build ",
    "set up ",
    "setup ",
)
CONNECT_SETUP_MARKERS = (
    "connect ",
    "help me connect",
    "is chatgpt connected",
    "is codex connected",
)


@dataclass(frozen=True)
class SpeechAudioCacheEntry:
    audio_bytes: bytes
    mime_type: str
    created_at: float


@dataclass(frozen=True)
class CallerContext:
    user_id: str | None
    email: str | None = None


def create_fastapi_app(application: ApiApplication | None = None) -> Any:
    try:
        from fastapi import FastAPI, Response, WebSocket, WebSocketDisconnect
    except ModuleNotFoundError as error:
        raise RuntimeError(
            "FastAPI is not installed. Run `python3 -m pip install -e .` first."
        ) from error

    if application is None:
        from .bootstrap import build_runtime_from_environment
        from .runtime_cache import cached_runtime_provider

        application = create_app(
            runtime_for_user=cached_runtime_provider(build_runtime_from_environment)
        )

    @asynccontextmanager
    async def lifespan(_fastapi_app: Any):
        stop_event = asyncio.Event()
        scheduler_task = None
        if application.scheduler is not None:
            scheduler_task = asyncio.create_task(
                run_scheduler_loop(
                    application.scheduler,
                    stop_event,
                    on_ready=application.delivery_notifier.publish,
                ),
                name="blob-scheduler",
            )
        try:
            yield
        finally:
            if scheduler_task is not None:
                stop_event.set()
                await scheduler_task

    fastapi_app = FastAPI(title="Blob Assistant API", lifespan=lifespan)
    fastapi_app.state.blob_application = application
    security_settings = ApiSecuritySettings.from_environment()
    install_api_security(fastapi_app, security_settings)
    speech_audio_cache: dict[str, SpeechAudioCacheEntry] = {}
    chat_logger = ChatSessionLogger.from_environment()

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
    def create_live_session(request: Request) -> Any:
        caller = _caller_from_request_if_configured(request)
        access_response = _access_gate_response(caller)
        if access_response is not None:
            return _access_gate_json_response(access_response)
        runtime_factory = (
            lambda: application.runtime_for_user(caller.user_id)
            if caller.user_id is not None
            else application.runtime
        )
        session = application.live_sessions.create(
            runtime_factory=runtime_factory,
            user_id=caller.user_id,
        )
        return {
            "session_id": session.id,
            "events": events_to_dicts(session.opening_events()),
        }

    @fastapi_app.get("/v1/connectors")
    def list_connectors(request: Request) -> Any:
        caller = _caller_from_request_if_configured(request)
        access_response = _access_gate_response(caller)
        if access_response is not None:
            return _access_gate_json_response(access_response)
        runtime = _runtime_for_caller(application, caller)
        return {
            "connectors": runtime.connector_statuses(),
            "connect_scopes": runtime.prepared_connector_scope_payloads(),
        }

    @fastapi_app.get("/v1/components")
    def list_components(request: Request) -> Any:
        caller = _caller_from_request_if_configured(request)
        access_response = _access_gate_response(caller)
        if access_response is not None:
            return _access_gate_json_response(access_response)
        runtime = _runtime_for_caller(application, caller)
        return {
            "components": [
                component_to_dict(component)
                for component in runtime.component_definitions()
            ],
        }

    @fastapi_app.get("/v1/task")
    def get_current_task(request: Request) -> Any:
        caller = _caller_from_request_if_configured(request)
        access_response = _access_gate_response(caller)
        if access_response is not None:
            return _access_gate_json_response(access_response)
        runtime = _runtime_for_caller(application, caller)
        task = runtime.current_task()
        component = runtime.current_task_component()
        return {
            "task": task_to_dict(
                task,
                runtime.current_task_run_entries(),
            ),
            "component": component_to_dict(component) if component is not None else None,
        }

    @fastapi_app.post("/v1/connectors/{connector_name}/connect")
    async def connect_connector(connector_name: str, request: Request) -> Any:
        from fastapi import HTTPException

        caller = _caller_from_request_if_configured(request)
        access_response = _access_gate_response(caller)
        if access_response is not None:
            return _access_gate_json_response(access_response)
        runtime = _runtime_for_caller(application, caller)

        try:
            body = await request.json()
        except Exception:
            body = {}
        raw_key = str((body or {}).get("key") or "").strip() or None
        project_id = str((body or {}).get("project_id") or "").strip() or None
        if project_id is not None and runtime.project_for_context(project_id) is None:
            raise HTTPException(
                status_code=404,
                detail="Project scope not found for this account.",
            )
        response = runtime.respond_to_connector_connection_change(
            connector_name,
            status="connected",
            raw_credential=raw_key,
            project_id=project_id,
        )
        final_status = runtime.connector_status_for_exact_scope(
            connector_name,
            project_id=project_id,
        )
        if final_status != "connected":
            # The runtime declined to connect (not approved, unknown connector,
            # or the key could not be stored). Surface the reason as an HTTP error
            # instead of a misleading 200.
            detail = response.speech or "Could not connect."
            code = 403 if "not approved" in detail.lower() else 400
            raise HTTPException(status_code=code, detail=detail)
        return {
            "connector": connector_name,
            "project_id": project_id,
            "status": final_status,
            "response": assistant_response_to_dict(response),
        }

    @fastapi_app.post("/v1/connectors/mcp/admit")
    async def admit_mcp_connector(request: Request) -> Any:
        from fastapi import HTTPException

        caller = _caller_from_request_if_configured(request)
        access_response = _access_gate_response(caller)
        if access_response is not None:
            return _access_gate_json_response(access_response)
        runtime = _runtime_for_caller(application, caller)

        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body or {}
        project_id = str(body.get("project_id") or "").strip() or None
        if project_id is not None and runtime.project_for_context(project_id) is None:
            raise HTTPException(
                status_code=404,
                detail="Project scope not found for this account.",
            )
        name = str(body.get("name") or "").strip()
        if not name:
            raise HTTPException(status_code=400, detail="Give the MCP server a name.")

        raw_actions = body.get("actions")
        if isinstance(raw_actions, list):
            actions = tuple(str(action).strip() for action in raw_actions if str(action).strip())
        else:
            actions = split_csv_field(str(raw_actions or ""))

        candidate = mcp_candidate_from_fields(
            name,
            docs_url=str(body.get("docs_url") or "").strip() or None,
            description=str(body.get("description") or "").strip(),
            transport=str(body.get("transport") or "").strip(),
            command=str(body.get("command") or "").strip() or None,
            endpoint=str(body.get("url") or "").strip() or None,
            actions=actions,
        )
        # Admission only: this records/evaluates the candidate. Tool execution
        # stays behind the connector policy gate and per-call approvals.
        decision, response = runtime.admit_mcp_candidate(
            candidate,
            project_id=project_id,
        )
        return {
            "name": name,
            "project_id": project_id,
            "status": decision.status.value,
            "response": assistant_response_to_dict(response),
        }

    @fastapi_app.post("/v1/connectors/{connector_name}/disconnect")
    async def disconnect_connector(connector_name: str, request: Request) -> Any:
        from fastapi import HTTPException

        caller = _caller_from_request_if_configured(request)
        access_response = _access_gate_response(caller)
        if access_response is not None:
            return _access_gate_json_response(access_response)
        runtime = _runtime_for_caller(application, caller)
        try:
            body = await request.json()
        except Exception:
            body = {}
        project_id = str((body or {}).get("project_id") or "").strip() or None
        if project_id is not None and runtime.project_for_context(project_id) is None:
            raise HTTPException(
                status_code=404,
                detail="Project scope not found for this account.",
            )
        response = runtime.respond_to_connector_connection_change(
            connector_name,
            status="not_connected",
            project_id=project_id,
        )
        return {
            "connector": connector_name,
            "project_id": project_id,
            "status": runtime.connector_status_for_exact_scope(
                connector_name,
                project_id=project_id,
            ),
            "response": assistant_response_to_dict(response),
        }

    @fastapi_app.get("/v1/deliveries")
    def get_pending_deliveries(request: Request) -> dict[str, object]:
        caller = _caller_from_request_if_configured(request)
        access_response = _access_gate_response(caller)
        if access_response is not None:
            return {
                "deliveries": [],
                "response": assistant_response_to_dict(access_response),
            }
        runtime = _runtime_for_caller(application, caller)
        envelopes = drain_pending_deliveries(
            application,
            caller,
            runtime,
            chat_logger,
        )
        return {
            "deliveries": delivery_envelopes_to_dicts(
                envelopes,
                runtime,
                speech_audio_cache,
            )
        }

    @fastapi_app.post("/v1/message")
    async def send_message(request: Request) -> dict[str, object]:
        caller = _caller_from_request_if_configured(request)
        access_response = _access_gate_response(caller)
        if access_response is not None:
            response = access_response
            chat_logger.log_response("http.locked.sleep", response)
            return assistant_response_to_dict(response)
        runtime = _runtime_for_caller(application, caller)
        try:
            body = await request.json()
        except Exception:
            body = {}
        text = str(body.get("text") or "").strip()
        if not text:
            from fastapi import HTTPException
            raise HTTPException(status_code=400, detail="text is required")
        message = TerminalMessage(text=text)
        chat_logger.log_user(text)
        if should_start_background_work(text, body):
            run = application.work_runs.start(
                text,
                lambda: _respond_if_entitled(caller, runtime, message),
                user_id=caller.user_id,
            )
            response = background_ack_response(run)
            chat_logger.log_response("http.work.ack", response)
            payload = assistant_response_to_dict(response)
            payload["work_run"] = work_run_to_dict(run)
            payload = attach_speech_audio(
                payload,
                runtime,
                speech_audio_cache,
            )
            return attach_pending_deliveries(
                payload,
                application,
                caller,
                runtime,
                chat_logger,
                speech_audio_cache,
            )

        response = runtime.respond(message)
        chat_logger.log_response("http.message.response", response)
        payload = attach_speech_audio(
            assistant_response_to_dict(response),
            runtime,
            speech_audio_cache,
        )
        return attach_pending_deliveries(
            payload,
            application,
            caller,
            runtime,
            chat_logger,
            speech_audio_cache,
        )

    @fastapi_app.get("/v1/work/{run_id}")
    def get_work_run(run_id: str, request: Request) -> Any:
        from fastapi import HTTPException

        caller = _caller_from_request_if_configured(request)
        access_response = _access_gate_response(caller)
        if access_response is not None:
            return _access_gate_json_response(access_response)
        runtime = _runtime_for_caller(application, caller)
        run = application.work_runs.get(run_id, user_id=caller.user_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Work run not found.")
        return work_run_to_dict(
            run,
            runtime=runtime,
            speech_audio_cache=speech_audio_cache,
        )

    @fastapi_app.post("/v1/nudge")
    async def send_idle_nudge(request: Request) -> dict[str, object]:
        caller = _caller_from_request_if_configured(request)
        access_response = _access_gate_response(caller)
        if access_response is not None:
            chat_logger.log_response("http.locked.nudge", access_response)
            return assistant_response_to_dict(access_response)
        runtime = _runtime_for_caller(application, caller)
        envelopes = drain_pending_deliveries(
            application,
            caller,
            runtime,
            chat_logger,
        )
        if envelopes:
            delivery_payloads = delivery_envelopes_to_dicts(
                envelopes,
                runtime,
                speech_audio_cache,
            )
            primary = dict(delivery_payloads[0]["response"])
            primary["deliveries"] = delivery_payloads
            return primary
        response = runtime.respond_to_idle_nudge()
        chat_logger.log_response("http.nudge.response", response)
        return attach_speech_audio(
            assistant_response_to_dict(response),
            runtime,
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
        caller = _caller_from_request_if_configured(request)
        access_response = _access_gate_response(caller)
        if access_response is not None:
            chat_logger.log_response("http.locked.audio", access_response)
            payload = assistant_response_to_dict(access_response)
            payload["transcript"] = ""
            return payload
        runtime = _runtime_for_caller(application, caller)
        # Upload problems must come back Blob-shaped (error + face + speech),
        # never a bare 4xx/500 the voice loop can't render or speak.
        try:
            form = await request.form()
        except Exception as exc:
            result = {
                "error": f"Audio upload parsing failed: {exc}",
                "transcript": "",
                "face_state": "error",
                "caption": "Upload failed",
                "speech": "That audio never made it to me in one piece. Try once more?",
            }
            chat_logger.log_http_payload("http.audio.error", result)
            return attach_speech_audio(result, runtime, speech_audio_cache)

        audio_file = form.get("audio")
        if audio_file is None or not hasattr(audio_file, "read"):
            result = {
                "error": "audio field required",
                "transcript": "",
                "face_state": "confused",
                "caption": "No audio",
                "speech": "The message arrived, but no audio came with it.",
            }
            chat_logger.log_http_payload("http.audio.error", result)
            return attach_speech_audio(result, runtime, speech_audio_cache)

        audio_bytes = await audio_file.read()
        filename = getattr(audio_file, "filename", None) or "audio.webm"

        # Use the user's Codex Cloud API key for transcription (Whisper).
        # Falls back to server env var only if set (useful for self-hosted setups).
        creds = runtime.connector_credentials("codex_cloud")
        api_key = creds.get("key", "") or os.environ.get("OPENAI_API_KEY", "").strip()

        transcript = ""
        transcription_completed = False
        openai_error: Exception | None = None
        if api_key:
            try:
                from server.connectors.codex_cloud import transcribe_audio_bytes
                transcript = transcribe_audio_bytes(audio_bytes, filename, api_key)
                transcription_completed = True
            except Exception as exc:
                openai_error = exc

        if (not api_key or openai_error is not None) and not transcription_completed:
            try:
                from server.reasoning import local_stt
                local_available = local_stt.local_stt_available()
            except Exception:
                local_available = False

            if local_available:
                try:
                    transcript = local_stt.transcribe_audio_bytes_local(
                        audio_bytes,
                        filename,
                    )
                    transcription_completed = True
                except Exception as exc:
                    result = {
                        "error": f"Transcription failed: {exc}",
                        "transcript": "",
                        "face_state": "error",
                        "caption": "Transcription failed",
                        "speech": "I couldn't hear that clearly. Try again.",
                    }
                    chat_logger.log_http_payload("http.audio.error", result)
                    return attach_speech_audio(
                        result,
                        runtime,
                        speech_audio_cache,
                    )

        if not api_key and not transcription_completed:
            result = {
                "error": "No OpenAI key available for transcription",
                "transcript": "",
                "face_state": "concerned",
                "caption": "Not connected",
                "speech": (
                    "Connect your OpenAI account first. Tap connect and paste "
                    "the key in the connector prompt; I do not take keys in chat. Or "
                    "install faster-whisper on the server for local transcription."
                ),
            }
            chat_logger.log_http_payload("http.audio.error", result)
            return attach_speech_audio(
                result,
                runtime,
                speech_audio_cache,
            )

        if openai_error is not None and not transcription_completed:
            result = {
                "error": f"Transcription failed: {openai_error}",
                "transcript": "",
                "face_state": "error",
                "caption": "Transcription failed",
                "speech": "I couldn't hear that clearly. Try again.",
            }
            chat_logger.log_http_payload("http.audio.error", result)
            return attach_speech_audio(
                result,
                runtime,
                speech_audio_cache,
            )

        if not transcript:
            result = {
                "transcript": "",
                "face_state": "confused",
                "caption": "Nothing heard",
                "speech": "I didn't catch anything. Try speaking a bit louder.",
            }
            chat_logger.log_http_payload("http.audio.empty", result)
            return attach_speech_audio(
                result,
                runtime,
                speech_audio_cache,
            )

        message = TerminalMessage(text=transcript)
        chat_logger.log_user(transcript)
        if should_start_background_work(transcript, {}):
            run = application.work_runs.start(
                transcript,
                lambda: _respond_if_entitled(caller, runtime, message),
                user_id=caller.user_id,
            )
            response = background_ack_response(run)
            chat_logger.log_response("http.audio.work.ack", response)
            result = assistant_response_to_dict(response)
            result["transcript"] = transcript
            result["work_run"] = work_run_to_dict(run)
            result = attach_speech_audio(result, runtime, speech_audio_cache)
            return attach_pending_deliveries(
                result,
                application,
                caller,
                runtime,
                chat_logger,
                speech_audio_cache,
            )

        response = runtime.respond(message)
        chat_logger.log_response("http.audio.response", response)
        result = assistant_response_to_dict(response)
        result["transcript"] = transcript
        result = attach_speech_audio(result, runtime, speech_audio_cache)
        return attach_pending_deliveries(
            result,
            application,
            caller,
            runtime,
            chat_logger,
            speech_audio_cache,
        )

    @fastapi_app.websocket("/v1/sessions/{session_id}/stream")
    async def live_session_stream(websocket: WebSocket, session_id: str) -> None:
        session = application.live_sessions.get(session_id)
        try:
            caller = _caller_from_request_if_configured(websocket)
        except Exception:
            await websocket.close(code=1008)
            return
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
        if session.user_id is not None and caller.user_id != session.user_id:
            await websocket.send_json(
                LiveServerEvent(
                    "error",
                    {
                        "code": "session_user_mismatch",
                        "message": "Live stream session belongs to a different user.",
                        "session_id": session_id,
                    },
                ).to_dict()
            )
            await websocket.close(code=1008)
            return
        access_response = _access_gate_response(caller)
        if access_response is not None:
            await websocket.send_json(
                _access_gate_live_event(access_response, session_id).to_dict()
            )
            await websocket.close(code=1008)
            return

        for event in session.status_events():
            await websocket.send_json(event.to_dict())

        runtime = session.assistant_session.runtime or _runtime_for_caller(
            application,
            caller,
        )
        delivery_user_id = delivery_user_id_for(caller, runtime)
        delivery_queue = (
            application.delivery_notifier.subscribe(delivery_user_id)
            if delivery_user_id is not None and application.deliveries is not None
            else None
        )

        async def send_waiting_deliveries() -> None:
            if delivery_user_id is None or application.deliveries is None:
                return
            envelopes = drain_pending_deliveries(
                application,
                caller,
                runtime,
                chat_logger,
            )
            for envelope in envelopes:
                for event in session.proactive_response_events(envelope.response):
                    await websocket.send_json(event.to_dict())

        try:
            await send_waiting_deliveries()
            while True:
                receive_task = asyncio.create_task(websocket.receive_json())
                notification_task = (
                    asyncio.create_task(delivery_queue.get())
                    if delivery_queue is not None
                    else None
                )
                waiters = {receive_task}
                if notification_task is not None:
                    waiters.add(notification_task)
                done, pending = await asyncio.wait(
                    waiters,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for pending_task in pending:
                    pending_task.cancel()
                if pending:
                    await asyncio.gather(*pending, return_exceptions=True)

                if notification_task is not None and notification_task in done:
                    access_response = _access_gate_response(caller)
                    if access_response is not None:
                        await websocket.send_json(
                            _access_gate_live_event(access_response, session_id).to_dict()
                        )
                        await websocket.close(code=1008)
                        return
                    await send_waiting_deliveries()

                if receive_task not in done:
                    continue
                try:
                    raw_event = receive_task.result()
                except WebSocketDisconnect:
                    return

                access_response = _access_gate_response(caller)
                if access_response is not None:
                    await websocket.send_json(
                        _access_gate_live_event(access_response, session_id).to_dict()
                    )
                    await websocket.close(code=1008)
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
        finally:
            if delivery_queue is not None and delivery_user_id is not None:
                application.delivery_notifier.unsubscribe(
                    delivery_user_id,
                    delivery_queue,
                )

    return fastapi_app


def events_to_dicts(events: list[LiveServerEvent]) -> list[dict[str, object]]:
    return [event.to_dict() for event in events]


def assistant_response_to_dict(response: Any) -> dict[str, object]:
    payload = {
        "face_state": response.face_state.value,
        "caption": response.caption,
        "speech": response.speech,
        "content": getattr(response, "content", None),
        "blocks": getattr(response, "blocks", None),
        "user_id": response.user_id,
        "session_id": response.session_id,
        "needs_connect": getattr(response, "needs_connect", None),
        "current_project": getattr(response, "current_project", None),
        "response_source": getattr(response, "response_source", None),
    }
    add_visual_response_fields(payload, response)
    return payload


def delivery_user_id_for(caller: CallerContext, runtime: Any) -> str | None:
    return caller.user_id or getattr(runtime, "schedule_user_id", None)


def drain_pending_deliveries(
    application: ApiApplication,
    caller: CallerContext,
    runtime: Any,
    chat_logger: ChatSessionLogger,
) -> list[DeliveryEnvelope]:
    user_id = delivery_user_id_for(caller, runtime)
    if user_id is None or application.deliveries is None:
        return []
    envelopes = application.deliveries.drain(user_id)
    for envelope in envelopes:
        chat_logger.log_response("http.schedule.delivery", envelope.response)
    return envelopes


def delivery_envelopes_to_dicts(
    envelopes: list[DeliveryEnvelope],
    runtime: Any,
    speech_audio_cache: dict[str, SpeechAudioCacheEntry],
) -> list[dict[str, object]]:
    payloads = []
    for envelope in envelopes:
        response_payload = attach_speech_audio(
            assistant_response_to_dict(envelope.response),
            runtime,
            speech_audio_cache,
        )
        payloads.append(
            {
                "id": envelope.delivery.id,
                "scheduled_for": envelope.delivery.scheduled_for,
                "response": response_payload,
            }
        )
    return payloads


def attach_pending_deliveries(
    payload: dict[str, object],
    application: ApiApplication,
    caller: CallerContext,
    runtime: Any,
    chat_logger: ChatSessionLogger,
    speech_audio_cache: dict[str, SpeechAudioCacheEntry],
) -> dict[str, object]:
    envelopes = drain_pending_deliveries(
        application,
        caller,
        runtime,
        chat_logger,
    )
    if envelopes:
        payload["deliveries"] = delivery_envelopes_to_dicts(
            envelopes,
            runtime,
            speech_audio_cache,
        )
    return payload


def work_run_to_dict(
    run: WorkRun,
    *,
    runtime: Any | None = None,
    speech_audio_cache: dict[str, SpeechAudioCacheEntry] | None = None,
) -> dict[str, object]:
    latest_event = run.latest_event()
    payload: dict[str, object] = {
        "id": run.id,
        "prompt": run.prompt,
        "status": run.status,
        "created_at": run.created_at,
        "updated_at": run.updated_at,
        "latest_event": work_run_event_to_dict(latest_event) if latest_event else None,
        "events": [work_run_event_to_dict(event) for event in run.events],
        "error": run.error,
        "response": None,
    }
    if run.response is not None:
        response_payload = assistant_response_to_dict(run.response)
        if runtime is not None and speech_audio_cache is not None:
            response_payload = attach_speech_audio(
                response_payload,
                runtime,
                speech_audio_cache,
            )
        payload["response"] = response_payload
    return payload


def work_run_event_to_dict(event: WorkRunEvent) -> dict[str, object]:
    return {
        "type": event.type,
        "message": event.message,
        "created_at": event.created_at,
    }


def background_ack_response(run: WorkRun) -> Any:
    return AssistantResponse(
        face_state=FaceState.WORKING,
        caption="Working",
        speech=(
            "Yep. I started that in the background. Little gears are chewing."
        ),
        content=f"Work run: {run.id}",
        response_source="server-background-ack",
    )


def should_start_background_work(text: str, body: dict[str, Any]) -> bool:
    command = text.strip().lower()
    if not command or is_connect_setup_text(command):
        return False
    if is_autopilot_start_phrase(command):
        return False
    if bool(body.get("background")):
        return True

    return any(marker in command for marker in BACKGROUND_WORK_MARKERS)


def is_connect_setup_text(command: str) -> bool:
    if any(marker in command for marker in CONNECT_SETUP_MARKERS):
        return True
    return command.startswith(("/connect", "connect app ", "connect connector "))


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


def speech_audio_provider() -> str | None:
    """Resolve which TTS connector should voice Blob, server-owned.

    `BLOB_TTS_PROVIDER` wins when set (`local`/`local_tts`, `elevenlabs`, or
    `off`/`none`). Otherwise keyless-local-first: piper when installed and
    configured, else elevenlabs; clients keep their device-voice fallback.
    """
    configured = os.environ.get("BLOB_TTS_PROVIDER", "").strip().lower()
    if configured in {"off", "none", "disabled"}:
        return None
    if configured in {"local", "local_tts", "piper"}:
        return "local_tts"
    if configured:
        return configured

    try:
        from server.reasoning import local_tts

        if local_tts.local_tts_available():
            return "local_tts"
    except Exception:
        pass
    return "elevenlabs"


def synthesize_speech_audio(
    runtime: Any,
    speech: str,
    speech_audio_cache: dict[str, SpeechAudioCacheEntry],
) -> dict[str, object]:
    from server.connectors.services import ServiceRequest

    provider = speech_audio_provider()
    if provider is None:
        return {
            "status": "disabled",
            "provider": "none",
            "summary": "Server speech audio is turned off (BLOB_TTS_PROVIDER).",
        }

    execution = runtime.execute_connector(
        ServiceRequest(
            service_name=provider,
            action_name="synthesize_speech",
            parameters={"text": speech},
        )
    )
    if not execution.decision.allowed:
        status = execution.decision.status.value
        data: dict[str, object] = {
            "status": status,
            "provider": provider,
            "summary": execution.decision.reason,
        }
        print(
            f"{provider} speech audio unavailable: {status} "
            f"({execution.decision.reason})",
            file=sys.stderr,
        )
        return data

    result = execution.result
    if result is None:
        print(
            f"{provider} speech audio unavailable: no result",
            file=sys.stderr,
        )
        return {
            "status": "failed",
            "provider": provider,
            "summary": f"{provider} did not return a result.",
        }

    audio_bytes = result.data.get("audio_bytes")
    if result.ok and isinstance(audio_bytes, bytes) and audio_bytes:
        mime_type = str(result.data.get("mime_type") or "audio/mpeg")
        audio_id = cache_speech_audio(speech_audio_cache, audio_bytes, mime_type)
        print(
            f"{provider} speech audio ready: "
            f"key={result.data.get('api_key_fingerprint', '')} "
            f"voice={result.data.get('voice_fingerprint', '')} "
            f"model={result.data.get('model_id', '')} "
            f"bytes={len(audio_bytes)}",
            file=sys.stderr,
        )
        return {
            "status": "ready",
            "provider": provider,
            "url": f"/v1/audio/replies/{audio_id}",
            "mime_type": mime_type,
            "expires_in_seconds": SPEECH_AUDIO_TTL_SECONDS,
            "model_id": str(result.data.get("model_id") or ""),
        }

    detail = str(result.data.get("detail") or "").strip()
    detail_suffix = f" detail={detail}" if detail else ""
    print(
        f"{provider} speech audio unavailable: {result.status.value} "
        f"({result.summary}) "
        f"key={result.data.get('api_key_fingerprint', '')} "
        f"voice={result.data.get('voice_fingerprint', '')}"
        f"{detail_suffix}",
        file=sys.stderr,
    )
    return {
        "status": result.status.value,
        "provider": provider,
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


def _runtime_for_caller(application: ApiApplication, caller: CallerContext) -> Any:
    if caller.user_id is None:
        return application.runtime
    return application.runtime_for_user(caller.user_id)


def _caller_from_request_if_configured(request: Any) -> CallerContext:
    """Resolve one caller through the selected deployment's identity boundary."""
    mode = operating_mode_from_environment()
    if mode == "local":
        return CallerContext(user_id=None)

    from fastapi import HTTPException

    if mode == "self_hosted":
        if not self_hosted_token_is_valid():
            raise HTTPException(
                status_code=503,
                detail=(
                    "Self-hosted Blob requires BLOB_SELF_HOSTED_TOKEN with at "
                    "least 32 characters."
                ),
            )
        auth_header = request.headers.get("authorization", "")
        scheme, separator, token = auth_header.partition(" ")
        token = token.strip()
        if scheme.lower() != "bearer" or not separator or not token:
            raise HTTPException(
                status_code=401,
                detail="Self-hosted owner token required.",
            )
        expected_token = self_hosted_token_from_environment()
        if not secrets.compare_digest(token, expected_token):
            raise HTTPException(
                status_code=401,
                detail="Self-hosted owner token rejected.",
            )
        user_id = (
            os.environ.get("ASSISTANT_LOCAL_USER_ID", "local-terminal").strip()
            or "local-terminal"
        )
        return CallerContext(user_id=user_id)

    supabase_url = os.environ.get("SUPABASE_URL", "").strip()
    supabase_key = (
        os.environ.get("SUPABASE_PUBLISHABLE_KEY")
        or os.environ.get("SUPABASE_ANON_KEY", "")
    ).strip()
    if not supabase_url or not supabase_key:
        raise HTTPException(
            status_code=503,
            detail=(
                "Hosted Blob requires SUPABASE_URL and a Supabase publishable key."
            ),
        )

    from server.auth.supabase import SupabaseAuthClient
    from server.auth.services import AuthProviderError

    auth_header = request.headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Sign in to connect a connector.")
    token = auth_header[len("Bearer "):].strip()
    try:
        user = SupabaseAuthClient(supabase_url, supabase_key).verify_token(token)
    except (AuthProviderError, Exception):
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
    return CallerContext(user_id=user.id, email=user.email)


def _caller_is_entitled(caller: CallerContext) -> bool:
    """Whether an authenticated caller may use Blob right now.

    The gate only bites for authenticated callers in ``hosted`` mode.
    ``local`` and owner-token ``self_hosted`` are single-owner profiles and
    always bypass billing. An authenticated hosted caller must be positively
    authorized by the database; missing configuration or an infrastructure
    error fails closed.
    """
    if operating_mode_from_environment() != "hosted":
        return True
    if caller.user_id is None:
        return False

    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        return False

    try:
        from server.storage.postgres import (
            PostgresAssistantRepository,
            connect_postgres,
        )

        connection = connect_postgres(database_url)
        try:
            return PostgresAssistantRepository(connection).is_entitled(
                caller.user_id
            )
        finally:
            connection.close()
    except Exception:
        return False


def _access_gate_response(caller: CallerContext) -> AssistantResponse | None:
    if _caller_is_entitled(caller):
        return None
    return _sleeping_wave_away_response(caller)


def _respond_if_entitled(
    caller: CallerContext,
    runtime: Any,
    message: TerminalMessage,
) -> AssistantResponse:
    """Recheck queued work at execution time before running the assistant."""
    access_response = _access_gate_response(caller)
    if access_response is not None:
        return access_response
    return runtime.respond(message)


def _access_gate_json_response(response: AssistantResponse) -> Any:
    from fastapi.responses import JSONResponse

    return JSONResponse(
        status_code=402,
        content=assistant_response_to_dict(response),
    )


def _access_gate_live_event(
    response: AssistantResponse,
    session_id: str,
) -> LiveServerEvent:
    payload = assistant_response_to_dict(response)
    payload["mic_open"] = False
    payload["session_id"] = session_id
    return LiveServerEvent("assistant.response", payload)


def _sleeping_wave_away_response(caller: CallerContext) -> Any:
    """Blob's forced-sleep reply for a lapsed, unpaid account.

    Blob will not work for free: he shows the sleeping face and states the
    account condition without steering a store build to outside payment.
    """
    from .personality import DEFAULT_VOICE_PROFILE

    return AssistantResponse(
        face_state=FaceState.SLEEPING,
        caption="Asleep",
        speech=DEFAULT_VOICE_PROFILE.locked_sleep_line,
        user_id=caller.user_id,
        response_source=ACCESS_GATE_RESPONSE_SOURCE,
    )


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
    # Container hosts (Fly.io, Cloud Run) conventionally inject PORT.
    port = int(
        os.environ.get("ASSISTANT_API_PORT")
        or os.environ.get("PORT")
        or "8000"
    )
    uvicorn.run(create_fastapi_app(), host=host, port=port)


if __name__ == "__main__":
    main()
