import subprocess
import unittest

from server.connectors.audio_effects import apply_robot_voice_filter


class AudioEffectsTests(unittest.TestCase):
    def test_robot_filter_runs_ffmpeg_and_returns_processed_audio(self) -> None:
        captured = {}

        def runner(command, **kwargs):  # type: ignore[no-untyped-def]
            captured["command"] = command
            captured["input"] = kwargs["input"]
            return subprocess.CompletedProcess(command, 0, stdout=b"robot-mp3", stderr=b"")

        result = apply_robot_voice_filter(
            b"plain-mp3",
            mime_type="audio/mpeg",
            ffmpeg_path="/usr/bin/ffmpeg",
            runner=runner,
        )

        self.assertTrue(result.applied)
        self.assertEqual(result.audio_bytes, b"robot-mp3")
        self.assertEqual(captured["input"], b"plain-mp3")
        self.assertIn("-af", captured["command"])

    def test_robot_filter_keeps_original_audio_when_ffmpeg_fails(self) -> None:
        def runner(command, **kwargs):  # type: ignore[no-untyped-def]
            return subprocess.CompletedProcess(command, 1, stdout=b"", stderr=b"bad filter")

        result = apply_robot_voice_filter(
            b"plain-mp3",
            mime_type="audio/mpeg",
            ffmpeg_path="/usr/bin/ffmpeg",
            runner=runner,
        )

        self.assertFalse(result.applied)
        self.assertEqual(result.audio_bytes, b"plain-mp3")
        self.assertIn("ffmpeg_failed", result.reason)

    def test_robot_filter_ignores_non_mp3_audio(self) -> None:
        result = apply_robot_voice_filter(b"wav", mime_type="audio/wav")

        self.assertFalse(result.applied)
        self.assertEqual(result.audio_bytes, b"wav")
        self.assertEqual(result.reason, "unsupported_mime_type")


if __name__ == "__main__":
    unittest.main()
