from __future__ import annotations

import os
from typing import Any

from .app import ApiApplication, create_app
from .live import LiveServerEvent
from .security import (
    ApiSecuritySettings,
    install_api_security,
    websocket_origin_allowed,
)


def create_fastapi_app(application: ApiApplication | None = None) -> Any:
    try:
        from fastapi import FastAPI, WebSocket, WebSocketDisconnect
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

    @fastapi_app.get("/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "name": application.name,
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
    def connect_connector(connector_name: str) -> dict[str, object]:
        response = application.runtime.respond_to_connector_connection_change(
            connector_name,
            status="connected",
        )
        return {
            "connector": connector_name,
            "status": application.runtime.connector_status_for(connector_name),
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

    @fastapi_app.websocket("/v1/sessions/{session_id}/stream")
    async def live_session_stream(websocket: WebSocket, session_id: str) -> None:
        session = application.live_sessions.get(session_id)
        if not websocket_origin_allowed(
            websocket.headers.get("origin"),
            security_settings.allowed_origins,
        ):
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
    return {
        "face_state": response.face_state.value,
        "caption": response.caption,
        "speech": response.speech,
        "user_id": response.user_id,
        "session_id": response.session_id,
    }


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


def main() -> None:
    try:
        import uvicorn
    except ModuleNotFoundError as error:
        raise SystemExit(
            "Uvicorn is not installed. Run `python3 -m pip install -e .` first."
        ) from error

    host = os.environ.get("ASSISTANT_API_HOST", "127.0.0.1")
    port = int(os.environ.get("ASSISTANT_API_PORT", "8000"))
    uvicorn.run(create_fastapi_app(), host=host, port=port)


if __name__ == "__main__":
    main()
