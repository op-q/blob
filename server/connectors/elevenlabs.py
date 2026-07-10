from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from hashlib import sha256

from .audio_effects import apply_robot_voice_filter, robot_filter_enabled
from .services import (
    ActionParameter,
    ServiceAction,
    ServiceRequest,
    ServiceResult,
    ServiceResultStatus,
)


ELEVENLABS_TEXT_TO_SPEECH_URL = "https://api.elevenlabs.io/v1/text-to-speech"
DEFAULT_ELEVENLABS_MODEL = "eleven_multilingual_v2"
DEFAULT_ELEVENLABS_OUTPUT_FORMAT = "mp3_44100_128"
MAX_SPEECH_TEXT_CHARS = 4000


ELEVENLABS_ACTIONS: tuple[ServiceAction, ...] = (
    ServiceAction(
        name="synthesize_speech",
        description="Generate spoken audio from Blob speech text.",
        requires_approval=False,
        risk_level="read",
        policy_status="allowed",
        parameters=(
            ActionParameter("text", "string", True, "Blob speech text to synthesize."),
        ),
    ),
)


@dataclass(frozen=True)
class ElevenLabsConnector:
    name = "elevenlabs"
    actions = ELEVENLABS_ACTIONS

    def __init__(
        self,
        api_key: str | None = None,
        voice_id: str | None = None,
        model_id: str | None = None,
        output_format: str | None = None,
        base_url: str = ELEVENLABS_TEXT_TO_SPEECH_URL,
        timeout_seconds: float = 30.0,
        opener=urllib.request.urlopen,
        audio_filter=apply_robot_voice_filter,
    ) -> None:
        object.__setattr__(
            self,
            "api_key",
            (api_key if api_key is not None else os.environ.get("ELEVENLABS_API_KEY", "")).strip(),
        )
        object.__setattr__(
            self,
            "voice_id",
            (voice_id if voice_id is not None else os.environ.get("ELEVENLABS_VOICE_ID", "")).strip(),
        )
        object.__setattr__(
            self,
            "model_id",
            (
                model_id
                if model_id is not None
                else os.environ.get("ELEVENLABS_MODEL_ID", DEFAULT_ELEVENLABS_MODEL)
            ).strip()
            or DEFAULT_ELEVENLABS_MODEL,
        )
        object.__setattr__(
            self,
            "output_format",
            (
                output_format
                if output_format is not None
                else os.environ.get("ELEVENLABS_OUTPUT_FORMAT", DEFAULT_ELEVENLABS_OUTPUT_FORMAT)
            ).strip()
            or DEFAULT_ELEVENLABS_OUTPUT_FORMAT,
        )
        object.__setattr__(self, "base_url", base_url.rstrip("/"))
        object.__setattr__(self, "timeout_seconds", timeout_seconds)
        object.__setattr__(self, "opener", opener)
        object.__setattr__(self, "audio_filter", audio_filter)

    def run(self, request: ServiceRequest) -> ServiceResult:
        if request.action_name != "synthesize_speech":
            return ServiceResult(
                summary=f"elevenlabs.{request.action_name} is not supported yet.",
                data={"configured": self.configured, "error": "unsupported_action"},
                status=ServiceResultStatus.UNSUPPORTED_ACTION,
            )

        text = normalize_speech_text(request.parameters.get("text"))
        if not text:
            return ServiceResult(
                summary="elevenlabs needs text to synthesize.",
                data={"configured": self.configured, "error": "missing_text"},
                status=ServiceResultStatus.MISSING_INPUT,
            )

        api_key = self.api_key
        if not api_key:
            return ServiceResult(
                summary="elevenlabs is not configured. Set ELEVENLABS_API_KEY.",
                data={"configured": False, "error": "missing_api_key"},
                status=ServiceResultStatus.NEEDS_CONFIG,
            )

        voice_id = self.voice_id
        if not voice_id:
            return ServiceResult(
                summary="elevenlabs needs ELEVENLABS_VOICE_ID for Blob's voice.",
                data={"configured": False, "error": "missing_voice_id"},
                status=ServiceResultStatus.NEEDS_CONFIG,
            )

        model_id = (
            self.model_id
            or DEFAULT_ELEVENLABS_MODEL
        )
        output_format = (
            self.output_format
            or DEFAULT_ELEVENLABS_OUTPUT_FORMAT
        )
        response = self.fetch_audio(
            api_key=api_key,
            voice_id=voice_id,
            model_id=model_id,
            output_format=output_format,
            text=text,
        )
        if isinstance(response, ServiceResult):
            return response

        audio_bytes = response
        audio_filter_applied = False
        audio_filter_reason = ""
        if robot_filter_enabled():
            filtered = self.audio_filter(audio_bytes, mime_type="audio/mpeg")
            audio_bytes = filtered.audio_bytes
            audio_filter_applied = filtered.applied
            audio_filter_reason = filtered.reason

        return ServiceResult(
            summary="elevenlabs generated Blob speech audio.",
            data={
                "configured": True,
                "provider": "elevenlabs",
                "audio_bytes": audio_bytes,
                "mime_type": "audio/mpeg",
                "voice_id": voice_id,
                "voice_fingerprint": fingerprint(voice_id),
                "api_key_fingerprint": fingerprint(api_key),
                "model_id": model_id,
                "output_format": output_format,
                "text_length": len(text),
                "audio_filter": "robot" if robot_filter_enabled() else "",
                "audio_filter_applied": audio_filter_applied,
                "audio_filter_reason": audio_filter_reason,
            },
            status=ServiceResultStatus.SUCCESS,
        )

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.voice_id)

    def fetch_audio(
        self,
        *,
        api_key: str,
        voice_id: str,
        model_id: str,
        output_format: str,
        text: str,
    ) -> bytes | ServiceResult:
        encoded_voice_id = urllib.parse.quote(voice_id, safe="")
        query = urllib.parse.urlencode({"output_format": output_format})
        url = f"{self.base_url}/{encoded_voice_id}?{query}"
        body = json.dumps({"text": text, "model_id": model_id}).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=body,
            headers={
                "Accept": "audio/mpeg",
                "Content-Type": "application/json",
                "User-Agent": "Blob/0.1",
                "xi-api-key": api_key,
            },
            method="POST",
        )

        try:
            with self.opener(request, timeout=self.timeout_seconds) as response:
                status = int(getattr(response, "status", getattr(response, "code", 200)))
                audio_bytes = response.read()
        except urllib.error.HTTPError as error:
            return tts_error_result(
                summary=f"elevenlabs failed with HTTP {error.code}.",
                error="http_error",
                api_key=api_key,
                voice_id=voice_id,
                status=error.code,
                detail=read_error_body(error),
            )
        except urllib.error.URLError as error:
            return tts_error_result(
                summary="elevenlabs could not be reached.",
                error="network_error",
                api_key=api_key,
                voice_id=voice_id,
                detail=str(error.reason),
            )
        except TimeoutError:
            return tts_error_result(
                summary="elevenlabs timed out.",
                error="timeout",
                api_key=api_key,
                voice_id=voice_id,
            )

        if status >= 400:
            return tts_error_result(
                summary=f"elevenlabs failed with HTTP {status}.",
                error="http_error",
                api_key=api_key,
                voice_id=voice_id,
                status=status,
            )

        if not audio_bytes:
            return tts_error_result(
                summary="elevenlabs returned empty audio.",
                error="empty_audio",
                api_key=api_key,
                voice_id=voice_id,
            )

        return audio_bytes


def normalize_speech_text(value: object) -> str:
    text = " ".join(str(value or "").strip().split())
    return text[:MAX_SPEECH_TEXT_CHARS]


def tts_error_result(
    *,
    summary: str,
    error: str,
    api_key: str = "",
    voice_id: str = "",
    status: int | None = None,
    detail: str = "",
) -> ServiceResult:
    data: dict[str, object] = {
        "configured": True,
        "error": error,
    }
    if status is not None:
        data["status"] = status
    if detail:
        data["detail"] = detail
    if api_key:
        data["api_key_fingerprint"] = fingerprint(api_key)
    if voice_id:
        data["voice_fingerprint"] = fingerprint(voice_id)
    return ServiceResult(summary=summary, data=data, status=ServiceResultStatus.FAILED)


def read_error_body(error: urllib.error.HTTPError) -> str:
    try:
        return error.read().decode("utf-8", errors="replace")[:500]
    except Exception:
        return ""


def fingerprint(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()[:10]
