from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any
from urllib import request

from server.assistant_api.session import FaceState

from .models import (
    ConversationMessage,
    MessageRole,
    ReasoningProvider,
    ReasoningRequest,
    ReasoningResponse,
)


OPENAI_RESPONSES_URL = "https://api.openai.com/v1/responses"
DEFAULT_OPENAI_MODEL = "gpt-5.4-mini"


@dataclass(frozen=True)
class OpenAIResponsesProvider(ReasoningProvider):
    api_key: str
    model: str = DEFAULT_OPENAI_MODEL
    base_url: str = OPENAI_RESPONSES_URL
    timeout_seconds: int = 30

    @classmethod
    def from_environment(cls) -> "OpenAIResponsesProvider | None":
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            return None

        return cls(
            api_key=api_key,
            model=os.environ.get("ASSISTANT_MODEL", DEFAULT_OPENAI_MODEL),
        )

    @property
    def name(self) -> str:
        return f"openai:{self.model}"

    def generate(self, request_payload: ReasoningRequest) -> ReasoningResponse:
        body = json.dumps(self._build_body(request_payload)).encode("utf-8")
        http_request = request.Request(
            self.base_url,
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with request.urlopen(http_request, timeout=self.timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))

        return ReasoningResponse(
            speech=extract_response_text(payload),
            suggested_face_state=FaceState.SPEAKING,
        )

    def _build_body(self, request_payload: ReasoningRequest) -> dict[str, Any]:
        system_messages = [
            message.content
            for message in request_payload.messages
            if message.role == MessageRole.SYSTEM
        ]
        conversation_messages = [
            message
            for message in request_payload.messages
            if message.role != MessageRole.SYSTEM
        ]

        return {
            "model": self.model,
            "instructions": "\n\n".join(system_messages),
            "input": [
                {
                    "role": openai_role(message),
                    "content": message.content,
                }
                for message in conversation_messages
            ],
        }


def openai_role(message: ConversationMessage) -> str:
    if message.role == MessageRole.TOOL:
        return "user"

    return message.role.value


def extract_response_text(payload: dict[str, Any]) -> str:
    output_text = payload.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text.strip()

    for output in payload.get("output", []):
        if not isinstance(output, dict):
            continue

        for content in output.get("content", []):
            if not isinstance(content, dict):
                continue

            text = content.get("text")
            if isinstance(text, str) and text.strip():
                return text.strip()

    return "I am here, but the model returned an empty response."
