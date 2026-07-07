import builtins
import unittest
from unittest.mock import patch

from server.reasoning import local_stt


class LocalSttTests(unittest.TestCase):
    def setUp(self) -> None:
        self.previous_available = local_stt._faster_whisper_available
        self.previous_model = local_stt._whisper_model
        local_stt._faster_whisper_available = None
        local_stt._whisper_model = None

    def tearDown(self) -> None:
        local_stt._faster_whisper_available = self.previous_available
        local_stt._whisper_model = self.previous_model

    def test_local_stt_available_returns_false_when_import_fails(self) -> None:
        original_import = builtins.__import__

        def fake_import(name, *args, **kwargs):  # type: ignore[no-untyped-def]
            if name == "faster_whisper" or name.startswith("faster_whisper."):
                raise ModuleNotFoundError("No module named 'faster_whisper'")
            return original_import(name, *args, **kwargs)

        with patch("builtins.__import__", fake_import):
            self.assertFalse(local_stt.local_stt_available())

        self.assertIs(local_stt._faster_whisper_available, False)

    def test_transcribe_audio_bytes_local_joins_fake_segments(self) -> None:
        fake_model = FakeWhisperModel()
        local_stt._whisper_model = fake_model

        transcript = local_stt.transcribe_audio_bytes_local(
            b"audio-bytes",
            "utterance.webm",
        )

        self.assertEqual(transcript, "hello Blob")
        self.assertEqual(fake_model.audio_bytes, b"audio-bytes")


class FakeSegment:
    def __init__(self, text: str) -> None:
        self.text = text


class FakeWhisperModel:
    def __init__(self) -> None:
        self.audio_bytes: bytes | None = None

    def transcribe(self, audio):  # type: ignore[no-untyped-def]
        self.audio_bytes = audio.read()
        return (
            [
                FakeSegment(" hello "),
                FakeSegment("Blob"),
                FakeSegment("  "),
            ],
            object(),
        )


if __name__ == "__main__":
    unittest.main()
