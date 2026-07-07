import unittest

from server.connectors.local_tts import LocalTtsConnector
from server.connectors.services import ServiceRequest, ServiceResultStatus
from server.reasoning import local_tts


def synth_request(text: str = "hello there") -> ServiceRequest:
    return ServiceRequest(
        service_name="local_tts",
        action_name="synthesize_speech",
        parameters={"text": text},
    )


class LocalTtsConnectorTests(unittest.TestCase):
    def test_synthesizes_audio_when_engine_available(self) -> None:
        connector = LocalTtsConnector(
            synthesizer=lambda text: (b"wav-bytes", "audio/wav"),
            availability=lambda: True,
        )

        result = connector.run(synth_request())

        self.assertEqual(result.status, ServiceResultStatus.SUCCESS)
        self.assertEqual(result.data["audio_bytes"], b"wav-bytes")
        self.assertEqual(result.data["mime_type"], "audio/wav")
        self.assertEqual(result.data["provider"], "local_tts")

    def test_reports_needs_config_when_engine_missing(self) -> None:
        connector = LocalTtsConnector(
            synthesizer=lambda text: (b"", ""),
            availability=lambda: False,
        )

        result = connector.run(synth_request())

        self.assertEqual(result.status, ServiceResultStatus.NEEDS_CONFIG)
        self.assertIn("BLOB_LOCAL_TTS_MODEL", result.summary)

    def test_missing_text_and_unsupported_action_are_truthful(self) -> None:
        connector = LocalTtsConnector(
            synthesizer=lambda text: (b"wav", "audio/wav"),
            availability=lambda: True,
        )

        empty = connector.run(synth_request(text="   "))
        self.assertEqual(empty.status, ServiceResultStatus.MISSING_INPUT)

        wrong = connector.run(
            ServiceRequest(
                service_name="local_tts",
                action_name="listen",
                parameters={},
            )
        )
        self.assertEqual(wrong.status, ServiceResultStatus.UNSUPPORTED_ACTION)

    def test_synthesis_crash_returns_failed_result(self) -> None:
        def broken(text: str) -> tuple[bytes, str]:
            raise RuntimeError("voice model corrupt")

        connector = LocalTtsConnector(synthesizer=broken, availability=lambda: True)

        result = connector.run(synth_request())

        self.assertEqual(result.status, ServiceResultStatus.FAILED)
        self.assertIn("voice model corrupt", result.summary)


class LocalTtsAdapterTests(unittest.TestCase):
    def test_unavailable_without_model_path(self) -> None:
        import os

        original = os.environ.pop("BLOB_LOCAL_TTS_MODEL", None)
        try:
            self.assertFalse(local_tts.local_tts_available())
        finally:
            if original is not None:
                os.environ["BLOB_LOCAL_TTS_MODEL"] = original

    def test_synthesis_raises_runtime_error_without_engine(self) -> None:
        import os

        original = os.environ.get("BLOB_LOCAL_TTS_MODEL")
        os.environ.pop("BLOB_LOCAL_TTS_MODEL", None)
        try:
            with self.assertRaises(RuntimeError):
                local_tts.synthesize_speech_bytes_local("hi")
        finally:
            if original is not None:
                os.environ["BLOB_LOCAL_TTS_MODEL"] = original


if __name__ == "__main__":
    unittest.main()
