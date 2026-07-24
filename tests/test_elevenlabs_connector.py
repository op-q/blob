import json
import os
import urllib.error
import urllib.parse
import unittest

from server.connectors.audio_effects import AudioFilterResult
from server.connectors.elevenlabs import ElevenLabsConnector
from server.connectors.services import ServiceRequest, ServiceResultStatus


class ElevenLabsConnectorTests(unittest.TestCase):
    def test_missing_api_key_returns_unconfigured_result(self) -> None:
        connector = ElevenLabsConnector(voice_id="voice-1", opener=ExplodingOpener())

        result = connector.run(
            ServiceRequest(
                service_name="elevenlabs",
                action_name="synthesize_speech",
                parameters={"text": "hello"},
            )
        )

        self.assertEqual(result.status, ServiceResultStatus.NEEDS_CONFIG)
        self.assertEqual(result.data["configured"], False)
        self.assertEqual(result.data["error"], "missing_api_key")

    def test_missing_voice_id_returns_unconfigured_result(self) -> None:
        connector = ElevenLabsConnector(
            api_key="xi-test",
            voice_id="",
            opener=ExplodingOpener(),
        )

        result = connector.run(
            ServiceRequest(
                service_name="elevenlabs",
                action_name="synthesize_speech",
                parameters={"text": "hello"},
            )
        )

        self.assertEqual(result.status, ServiceResultStatus.NEEDS_CONFIG)
        self.assertEqual(result.data["configured"], False)
        self.assertEqual(result.data["error"], "missing_voice_id")

    def test_synthesize_speech_posts_text_and_returns_mp3_bytes(self) -> None:
        opener = CapturingOpener(b"mp3-bytes")
        connector = ElevenLabsConnector(
            api_key="xi-test",
            voice_id="voice-1",
            model_id="eleven_flash_v2_5",
            opener=opener,
            output_format="mp3_44100_128",
        )

        result = connector.run(
            ServiceRequest(
                service_name="elevenlabs",
                action_name="synthesize_speech",
                parameters={"text": "  hello   Blob  "},
            )
        )

        self.assertEqual(result.status, ServiceResultStatus.SUCCESS)
        self.assertEqual(result.data["audio_bytes"], b"mp3-bytes")
        self.assertEqual(result.data["mime_type"], "audio/mpeg")
        self.assertEqual(result.data["provider"], "elevenlabs")
        self.assertEqual(result.data["model_id"], "eleven_flash_v2_5")
        self.assertNotIn("voice_id", result.data)
        self.assertNotIn("voice_fingerprint", result.data)
        self.assertNotIn("api_key_fingerprint", result.data)

        self.assertIsNotNone(opener.request)
        parsed_url = urllib.parse.urlparse(opener.request.full_url)
        self.assertEqual(parsed_url.path, "/v1/text-to-speech/voice-1")
        self.assertEqual(
            urllib.parse.parse_qs(parsed_url.query)["output_format"],
            ["mp3_44100_128"],
        )
        self.assertEqual(opener.request.get_header("Xi-api-key"), "xi-test")
        self.assertEqual(opener.request.get_header("Content-type"), "application/json")
        self.assertEqual(opener.timeout, 30.0)
        self.assertEqual(
            json.loads(opener.request.data.decode("utf-8")),
            {"text": "hello Blob", "model_id": "eleven_flash_v2_5"},
        )

    def test_optional_robot_filter_can_post_process_audio(self) -> None:
        opener = CapturingOpener(b"plain-mp3")
        connector = ElevenLabsConnector(
            api_key="xi-test",
            voice_id="voice-1",
            opener=opener,
            audio_filter=lambda audio, *, mime_type: AudioFilterResult(
                audio_bytes=b"robot-mp3",
                applied=True,
            ),
        )

        with patched_env("ELEVENLABS_ROBOT_FILTER", "1"):
            result = connector.run(
                ServiceRequest(
                    service_name="elevenlabs",
                    action_name="synthesize_speech",
                    parameters={"text": "hello"},
                )
            )

        self.assertEqual(result.status, ServiceResultStatus.SUCCESS)
        self.assertEqual(result.data["audio_bytes"], b"robot-mp3")
        self.assertEqual(result.data["audio_filter"], "robot")
        self.assertEqual(result.data["audio_filter_applied"], True)

    def test_failure_results_do_not_include_credential_derived_fields(self) -> None:
        connector = ElevenLabsConnector(
            api_key="xi-private-marker",
            voice_id="voice-private-marker",
            opener=FailingOpener(),
        )

        result = connector.run(
            ServiceRequest(
                service_name="elevenlabs",
                action_name="synthesize_speech",
                parameters={"text": "hello"},
            )
        )

        self.assertEqual(result.status, ServiceResultStatus.FAILED)
        self.assertNotIn("voice_id", result.data)
        self.assertNotIn("voice_fingerprint", result.data)
        self.assertNotIn("api_key_fingerprint", result.data)


class FakeHTTPResponse:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self.body = body
        self.status = status

    def __enter__(self):  # type: ignore[no-untyped-def]
        return self

    def __exit__(self, *args):  # type: ignore[no-untyped-def]
        return None

    def read(self) -> bytes:
        return self.body


class CapturingOpener:
    def __init__(self, body: bytes) -> None:
        self.body = body
        self.request = None
        self.timeout = None

    def __call__(self, request, timeout):  # type: ignore[no-untyped-def]
        self.request = request
        self.timeout = timeout
        return FakeHTTPResponse(self.body)


class ExplodingOpener:
    def __call__(self, request, timeout):  # type: ignore[no-untyped-def]
        raise AssertionError("opener should not be called without configuration")


class FailingOpener:
    def __call__(self, request, timeout):  # type: ignore[no-untyped-def]
        raise urllib.error.URLError("provider unavailable")


class patched_env:
    def __init__(self, key: str, value: str) -> None:
        self.key = key
        self.value = value
        self.original = None

    def __enter__(self) -> None:
        self.original = os.environ.get(self.key)
        os.environ[self.key] = self.value

    def __exit__(self, *args):  # type: ignore[no-untyped-def]
        if self.original is None:
            os.environ.pop(self.key, None)
        else:
            os.environ[self.key] = self.original


if __name__ == "__main__":
    unittest.main()
