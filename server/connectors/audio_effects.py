from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from collections.abc import Callable


DEFAULT_ROBOT_FILTER = (
    "highpass=f=110,"
    "lowpass=f=5200,"
    "afftfilt=real='hypot(re,im)*cos(atan2(im,re))':imag='hypot(re,im)*sin(atan2(im,re))',"
    "aecho=0.35:0.35:18:0.18,"
    "chorus=0.35:0.55:35:0.35:0.25:2"
)


@dataclass(frozen=True)
class AudioFilterResult:
    audio_bytes: bytes
    applied: bool
    reason: str = ""


def robot_filter_enabled() -> bool:
    raw = os.environ.get("ELEVENLABS_ROBOT_FILTER", "").strip().lower()
    return raw in {"1", "true", "yes", "on", "robot"}


def apply_robot_voice_filter(
    audio_bytes: bytes,
    *,
    mime_type: str,
    ffmpeg_path: str | None = None,
    runner: Callable[..., subprocess.CompletedProcess[bytes]] = subprocess.run,
) -> AudioFilterResult:
    if not audio_bytes:
        return AudioFilterResult(audio_bytes=audio_bytes, applied=False, reason="empty_audio")

    if mime_type != "audio/mpeg":
        return AudioFilterResult(
            audio_bytes=audio_bytes,
            applied=False,
            reason="unsupported_mime_type",
        )

    ffmpeg = ffmpeg_path or shutil.which("ffmpeg")
    if not ffmpeg:
        return AudioFilterResult(
            audio_bytes=audio_bytes,
            applied=False,
            reason="ffmpeg_missing",
        )

    filter_chain = os.environ.get("ELEVENLABS_ROBOT_FILTER_CHAIN", "").strip()
    if not filter_chain:
        filter_chain = DEFAULT_ROBOT_FILTER

    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        "pipe:0",
        "-af",
        filter_chain,
        "-f",
        "mp3",
        "pipe:1",
    ]
    try:
        completed = runner(
            command,
            input=audio_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except OSError as error:
        return AudioFilterResult(
            audio_bytes=audio_bytes,
            applied=False,
            reason=f"ffmpeg_error:{error}",
        )

    if completed.returncode != 0 or not completed.stdout:
        stderr = completed.stderr.decode("utf-8", errors="replace")[:160]
        return AudioFilterResult(
            audio_bytes=audio_bytes,
            applied=False,
            reason=f"ffmpeg_failed:{stderr}",
        )

    return AudioFilterResult(audio_bytes=completed.stdout, applied=True)
