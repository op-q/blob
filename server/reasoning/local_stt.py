from __future__ import annotations

import io
import os
import threading
from typing import Any

_faster_whisper_available: bool | None = None
_whisper_model: Any | None = None
_whisper_model_lock = threading.Lock()


def local_stt_available() -> bool:
    """Return whether the optional faster-whisper adapter can be imported."""
    global _faster_whisper_available
    if _faster_whisper_available is not None:
        return _faster_whisper_available

    try:
        import faster_whisper  # noqa: F401
    except Exception:
        _faster_whisper_available = False
    else:
        _faster_whisper_available = True
    return _faster_whisper_available


def transcribe_audio_bytes_local(audio_bytes: bytes, filename: str) -> str:
    """Transcribe audio bytes with the optional local faster-whisper model."""
    try:
        model = _local_whisper_model()
        segments, _info = model.transcribe(io.BytesIO(audio_bytes))
        return " ".join(
            str(getattr(segment, "text", "")).strip()
            for segment in segments
            if str(getattr(segment, "text", "")).strip()
        ).strip()
    except Exception as exc:
        raise RuntimeError(
            f"Local STT transcription failed for {filename}: {exc}"
        ) from exc


def _local_whisper_model() -> Any:
    global _whisper_model
    if _whisper_model is not None:
        return _whisper_model

    with _whisper_model_lock:
        if _whisper_model is not None:
            return _whisper_model

        try:
            from faster_whisper import WhisperModel
        except Exception as exc:
            raise RuntimeError(
                "Local STT is unavailable. Install faster-whisper on the server."
            ) from exc

        model_name = os.environ.get("BLOB_LOCAL_STT_MODEL", "base").strip() or "base"
        try:
            _whisper_model = WhisperModel(
                model_name,
                device="cpu",
                compute_type="int8",
            )
        except Exception as exc:
            raise RuntimeError(
                f"Local STT model {model_name!r} could not be loaded: {exc}"
            ) from exc
        return _whisper_model
