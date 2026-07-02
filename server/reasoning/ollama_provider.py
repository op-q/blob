from __future__ import annotations

import json
import os
import re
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


DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_OLLAMA_TIMEOUT_SECONDS = 120
# Enough room for two complete short sentences so the line finishes instead of
# being truncated mid-word; output is trimmed to two sentences downstream.
DEFAULT_OLLAMA_NUM_PREDICT = 120
DEFAULT_OLLAMA_CLOUD_NUM_PREDICT = 512
# Warm temperature + repeat penalty fight the "repeats himself / boring" failure on
# small local models by discouraging echoing prior turns and prompt examples,
# without tipping into the run-on incoherence seen at very high temperatures.
DEFAULT_OLLAMA_TEMPERATURE = 0.9
DEFAULT_OLLAMA_REPEAT_PENALTY = 1.3
DEFAULT_OLLAMA_TOP_P = 0.92


class OllamaProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class OllamaReasoningProvider(ReasoningProvider):
    model: str
    base_url: str = DEFAULT_OLLAMA_BASE_URL
    api_key: str = ""
    timeout_seconds: int = DEFAULT_OLLAMA_TIMEOUT_SECONDS
    num_predict: int = DEFAULT_OLLAMA_NUM_PREDICT
    temperature: float = DEFAULT_OLLAMA_TEMPERATURE
    repeat_penalty: float = DEFAULT_OLLAMA_REPEAT_PENALTY
    top_p: float = DEFAULT_OLLAMA_TOP_P

    @classmethod
    def from_environment(cls) -> "OllamaReasoningProvider | None":
        model = os.environ.get("OLLAMA_MODEL", "").strip()
        if not model:
            return None

        return cls(
            model=model,
            base_url=os.environ.get("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL).strip()
            or DEFAULT_OLLAMA_BASE_URL,
            api_key=os.environ.get("OLLAMA_API_KEY", "").strip(),
            num_predict=ollama_num_predict_from_environment(
                base_url=os.environ.get("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL),
            ),
            temperature=env_float(
                "OLLAMA_TEMPERATURE",
                DEFAULT_OLLAMA_TEMPERATURE,
            ),
            repeat_penalty=env_float(
                "OLLAMA_REPEAT_PENALTY",
                DEFAULT_OLLAMA_REPEAT_PENALTY,
            ),
            top_p=env_float("OLLAMA_TOP_P", DEFAULT_OLLAMA_TOP_P),
        )

    @property
    def name(self) -> str:
        return f"ollama:{self.model}"

    def generate(self, request_payload: ReasoningRequest) -> ReasoningResponse:
        if self.requires_cloud_api_key() and not self.api_key:
            raise OllamaProviderError(
                "Ollama Cloud direct API requires OLLAMA_API_KEY when "
                "OLLAMA_BASE_URL=https://ollama.com. Create an Ollama API key, "
                "or use local Ollama cloud offload with OLLAMA_BASE_URL=http://localhost:11434."
            )

        body = json.dumps(self._build_body(request_payload)).encode("utf-8")
        http_request = request.Request(
            f"{self.base_url.rstrip('/')}/api/chat",
            data=body,
            headers=self._headers(),
            method="POST",
        )

        try:
            with request.urlopen(http_request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            message = exc.read().decode("utf-8", errors="replace")
            if exc.code == 401 and self.requires_cloud_api_key():
                raise OllamaProviderError(
                    "Ollama Cloud rejected the API key. Check OLLAMA_API_KEY, "
                    "then restart the Blob server."
                ) from exc
            raise OllamaProviderError(
                f"Ollama request failed: {exc.code} {message}"
            ) from exc
        except error.URLError as exc:
            raise OllamaProviderError(
                f"Could not reach Ollama at {self.base_url}: {exc.reason}"
            ) from exc
        except json.JSONDecodeError as exc:
            raise OllamaProviderError("Ollama response was not valid JSON.") from exc

        speech = extract_ollama_message_text(payload)
        return ReasoningResponse(
            speech=strip_thinking(speech)
            or "I am here, but Ollama returned an empty response.",
            suggested_face_state=FaceState.SPEAKING,
        )

    def _build_body(self, request_payload: ReasoningRequest) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": [
                {
                    "role": ollama_role(message),
                    "content": message.content,
                }
                for message in request_payload.messages
            ],
            "options": {
                "num_predict": self.effective_num_predict(),
                "temperature": self.temperature,
                "repeat_penalty": self.repeat_penalty,
                "top_p": self.top_p,
            },
            "stream": False,
            "think": False,
        }

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def requires_cloud_api_key(self) -> bool:
        return self.base_url.rstrip("/") == "https://ollama.com"

    def effective_num_predict(self) -> int:
        if self.requires_cloud_api_key():
            return max(self.num_predict, DEFAULT_OLLAMA_CLOUD_NUM_PREDICT)
        return self.num_predict


def ollama_role(message: ConversationMessage) -> str:
    if message.role == MessageRole.TOOL:
        return "user"

    return message.role.value


def extract_ollama_message_text(payload: dict[str, Any]) -> str:
    message = payload.get("message")
    if not isinstance(message, dict):
        return ""

    content = message.get("content")
    if not isinstance(content, str):
        return ""

    return content.strip()


def strip_thinking(content: str) -> str:
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
    return content


def env_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    if value is None:
        return default

    try:
        return int(value)
    except ValueError:
        return default


def ollama_num_predict_from_environment(*, base_url: str) -> int:
    configured = env_int("OLLAMA_NUM_PREDICT", DEFAULT_OLLAMA_NUM_PREDICT)
    if base_url.strip().rstrip("/") == "https://ollama.com":
        return max(configured, DEFAULT_OLLAMA_CLOUD_NUM_PREDICT)
    return configured


def env_float(name: str, default: float) -> float:
    value = os.environ.get(name)
    if value is None:
        return default

    try:
        return float(value)
    except ValueError:
        return default
