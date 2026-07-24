from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any
from urllib import error, request

from server.assistant_api.session import FaceState

from .models import (
    ConversationMessage,
    MessageRole,
    ReasoningProvider,
    ReasoningRequest,
    ReasoningResponse,
)


ANTHROPIC_MESSAGES_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_API_VERSION = "2023-06-01"
DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5"
DEFAULT_ANTHROPIC_MAX_TOKENS = 512


class AnthropicProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class AnthropicMessagesProvider(ReasoningProvider):
    api_key: str
    model: str = DEFAULT_ANTHROPIC_MODEL
    base_url: str = ANTHROPIC_MESSAGES_URL
    timeout_seconds: int = 30
    max_tokens: int = DEFAULT_ANTHROPIC_MAX_TOKENS

    @classmethod
    def from_environment(cls) -> "AnthropicMessagesProvider | None":
        api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        if not api_key:
            return None
        model = (
            os.environ.get("ANTHROPIC_MODEL", DEFAULT_ANTHROPIC_MODEL).strip()
            or DEFAULT_ANTHROPIC_MODEL
        )
        return cls(api_key=api_key, model=model)

    @property
    def name(self) -> str:
        return f"anthropic:{self.model}"

    def generate(self, request_payload: ReasoningRequest) -> ReasoningResponse:
        body = json.dumps(self._build_body(request_payload)).encode("utf-8")
        http_request = request.Request(
            self.base_url,
            data=body,
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": ANTHROPIC_API_VERSION,
                "content-type": "application/json",
            },
            method="POST",
        )
        try:
            with request.urlopen(
                http_request,
                timeout=self.timeout_seconds,
            ) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            if exc.code in {401, 403}:
                raise AnthropicProviderError(
                    "Anthropic rejected ANTHROPIC_API_KEY. Check the key and restart Blob."
                ) from exc
            raise AnthropicProviderError(
                f"Anthropic request failed with HTTP {exc.code}."
            ) from exc
        except error.URLError as exc:
            raise AnthropicProviderError(
                f"Could not reach Anthropic: {exc.reason}"
            ) from exc
        except TimeoutError as exc:
            raise AnthropicProviderError(
                f"Anthropic request timed out after {self.timeout_seconds}s."
            ) from exc
        except json.JSONDecodeError as exc:
            raise AnthropicProviderError(
                "Anthropic response was not valid JSON."
            ) from exc

        speech = extract_anthropic_text(payload)
        if not speech:
            raise AnthropicProviderError(
                "Anthropic returned no text content."
            )
        return ReasoningResponse(
            speech=speech,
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
            "max_tokens": self.max_tokens,
            "system": "\n\n".join(system_messages),
            "messages": [
                {
                    "role": anthropic_role(message),
                    "content": message.content,
                }
                for message in conversation_messages
            ],
        }


def anthropic_role(message: ConversationMessage) -> str:
    if message.role == MessageRole.TOOL:
        return "user"
    return message.role.value


def extract_anthropic_text(payload: dict[str, Any]) -> str:
    content = payload.get("content")
    if not isinstance(content, list):
        return ""
    text_parts: list[str] = []
    for block in content:
        if not isinstance(block, dict) or block.get("type") != "text":
            continue
        text = block.get("text")
        if isinstance(text, str) and text.strip():
            text_parts.append(text.strip())
    return "\n".join(text_parts)
