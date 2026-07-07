from __future__ import annotations

import io
import os
import threading
import wave
from typing import Any

_piper_available: bool | None = None
_piper_voice: Any | None = None
_piper_voice_lock = threading.Lock()


def local_tts_model_path() -> str:
    return os.environ.get("BLOB_LOCAL_TTS_MODEL", "").strip()


def local_tts_available() -> bool:
    """Return whether the optional piper adapter can synthesize speech.

    Requires both the piper package and a configured voice model path;
    without a model there is nothing sane to load, so the TTS provider
    order should fall through to the next option.
    """
    if not local_tts_model_path():
        return False

    global _piper_available
    if _piper_available is not None:
        return _piper_available

    try:
        import piper  # noqa: F401
    except Exception:
        _piper_available = False
    else:
        _piper_available = True
    return _piper_available


def synthesize_speech_bytes_local(text: str) -> tuple[bytes, str]:
    """Synthesize speech with the optional local piper voice.

    Returns (audio_bytes, mime_type). Raises RuntimeError when piper or the
    configured voice model is unavailable or synthesis fails.
    """
    try:
        voice = _local_piper_voice()
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav_file:
            # piper 1.x exposes synthesize(text, wav_file); newer builds use
            # synthesize_wav. Both write a complete WAV stream.
            synthesize = getattr(voice, "synthesize_wav", None) or voice.synthesize
            synthesize(text, wav_file)
        audio_bytes = buffer.getvalue()
    except Exception as exc:
        raise RuntimeError(f"Local TTS synthesis failed: {exc}") from exc

    if not audio_bytes:
        raise RuntimeError("Local TTS returned empty audio.")
    return audio_bytes, "audio/wav"


def _local_piper_voice() -> Any:
    global _piper_voice
    if _piper_voice is not None:
        return _piper_voice

    with _piper_voice_lock:
        if _piper_voice is not None:
            return _piper_voice

        model_path = local_tts_model_path()
        if not model_path:
            raise RuntimeError(
                "Local TTS is unavailable. Set BLOB_LOCAL_TTS_MODEL to a piper voice model path."
            )

        try:
            from piper import PiperVoice
        except Exception as exc:
            raise RuntimeError(
                "Local TTS is unavailable. Install piper-tts on the server."
            ) from exc

        try:
            _piper_voice = PiperVoice.load(model_path)
        except Exception as exc:
            raise RuntimeError(
                f"Local TTS voice {model_path!r} could not be loaded: {exc}"
            ) from exc
        return _piper_voice
