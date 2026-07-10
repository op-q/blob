from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .audio_effects import apply_robot_voice_filter, robot_filter_enabled
from .elevenlabs import normalize_speech_text
from .services import (
    ActionParameter,
    ServiceAction,
    ServiceRequest,
    ServiceResult,
    ServiceResultStatus,
)


LOCAL_TTS_ACTIONS: tuple[ServiceAction, ...] = (
    ServiceAction(
        name="synthesize_speech",
        description="Generate spoken audio from Blob speech text with the local voice engine.",
        requires_approval=False,
        risk_level="read",
        policy_status="allowed",
        parameters=(
            ActionParameter("text", "string", True, "Blob speech text to synthesize."),
        ),
    ),
)


def _default_synthesizer(text: str) -> tuple[bytes, str]:
    from server.reasoning import local_tts

    return local_tts.synthesize_speech_bytes_local(text)


def _default_availability() -> bool:
    from server.reasoning import local_tts

    return local_tts.local_tts_available()


@dataclass(frozen=True)
class LocalTtsConnector:
    """Keyless self-hosted TTS (piper) behind the same connector boundary as
    elevenlabs, so the speech-audio path needs no provider-specific code."""

    name = "local_tts"
    actions = LOCAL_TTS_ACTIONS

    def __init__(
        self,
        synthesizer: Callable[[str], tuple[bytes, str]] | None = None,
        availability: Callable[[], bool] | None = None,
        audio_filter=apply_robot_voice_filter,
    ) -> None:
        object.__setattr__(self, "synthesizer", synthesizer or _default_synthesizer)
        object.__setattr__(self, "availability", availability or _default_availability)
        object.__setattr__(self, "audio_filter", audio_filter)

    def run(self, request: ServiceRequest) -> ServiceResult:
        if request.action_name != "synthesize_speech":
            return ServiceResult(
                summary=f"local_tts.{request.action_name} is not supported yet.",
                data={"configured": self.configured, "error": "unsupported_action"},
                status=ServiceResultStatus.UNSUPPORTED_ACTION,
            )

        text = normalize_speech_text(request.parameters.get("text"))
        if not text:
            return ServiceResult(
                summary="local_tts needs text to synthesize.",
                data={"configured": self.configured, "error": "missing_text"},
                status=ServiceResultStatus.MISSING_INPUT,
            )

        if not self.configured:
            return ServiceResult(
                summary=(
                    "local_tts is not configured. Install piper-tts and set "
                    "BLOB_LOCAL_TTS_MODEL to a voice model path."
                ),
                data={"configured": False, "error": "missing_engine"},
                status=ServiceResultStatus.NEEDS_CONFIG,
            )

        try:
            audio_bytes, mime_type = self.synthesizer(text)
        except Exception as exc:
            return ServiceResult(
                summary=f"local_tts synthesis failed: {exc}",
                data={"configured": True, "error": "synthesis_failed", "detail": str(exc)},
                status=ServiceResultStatus.FAILED,
            )

        if not audio_bytes:
            return ServiceResult(
                summary="local_tts returned empty audio.",
                data={"configured": True, "error": "empty_audio"},
                status=ServiceResultStatus.FAILED,
            )

        audio_filter_applied = False
        audio_filter_reason = ""
        if robot_filter_enabled():
            filtered = self.audio_filter(audio_bytes, mime_type=mime_type)
            audio_bytes = filtered.audio_bytes
            audio_filter_applied = filtered.applied
            audio_filter_reason = filtered.reason

        return ServiceResult(
            summary="local_tts generated Blob speech audio.",
            data={
                "configured": True,
                "provider": "local_tts",
                "engine": "piper",
                "audio_bytes": audio_bytes,
                "mime_type": mime_type,
                "text_length": len(text),
                "audio_filter": "robot" if robot_filter_enabled() else "",
                "audio_filter_applied": audio_filter_applied,
                "audio_filter_reason": audio_filter_reason,
            },
            status=ServiceResultStatus.SUCCESS,
        )

    @property
    def configured(self) -> bool:
        try:
            return bool(self.availability())
        except Exception:
            return False
