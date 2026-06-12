import unittest

from server.assistant_api.personality import VoiceProfile
from server.assistant_api.session import (
    AssistantResponse,
    AssistantSession,
    FaceState,
    parse_terminal_message,
)


class AssistantSessionTests(unittest.TestCase):
    def test_assistant_starts_sleeping(self) -> None:
        session = AssistantSession()

        response = session.opening_response()

        self.assertFalse(session.awake)
        self.assertEqual(response.face_state, FaceState.SLEEPING)

    def test_assistant_ignores_non_wake_messages_while_sleeping(self) -> None:
        session = AssistantSession()

        response = session.respond(parse_terminal_message("hello"))

        self.assertFalse(session.awake)
        self.assertEqual(response.face_state, FaceState.SLEEPING)

    def test_assistant_wakes_on_wake_word(self) -> None:
        session = AssistantSession()

        response = session.respond(parse_terminal_message("blob"))

        self.assertTrue(session.awake)
        self.assertEqual(response.face_state, FaceState.WAKING)

    def test_status_reports_previous_face_state(self) -> None:
        session = AssistantSession()
        session.respond(parse_terminal_message("blob"))

        response = session.respond(parse_terminal_message("status"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("waking", response.speech)

    def test_voice_prefix_sets_message_mode(self) -> None:
        message = parse_terminal_message("voice: hey assistant")

        self.assertEqual(message.mode, "voice")
        self.assertEqual(message.text, "hey assistant")

    def test_sleep_command_returns_to_sleeping(self) -> None:
        session = AssistantSession()
        session.respond(parse_terminal_message("blob"))

        response = session.respond(parse_terminal_message("sleep"))

        self.assertFalse(session.awake)
        self.assertEqual(response.face_state, FaceState.SLEEPING)

    def test_awake_session_routes_connector_commands_to_runtime(self) -> None:
        from server.assistant_api.runtime import AssistantRuntime

        session = AssistantSession(runtime=AssistantRuntime())
        session.respond(parse_terminal_message("blob"))

        response = session.respond(parse_terminal_message("connectors"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("connector.calendar", response.speech)

    def test_awake_session_routes_open_discussion_to_runtime(self) -> None:
        session = AssistantSession(runtime=FakeRuntime())
        session.respond(parse_terminal_message("blob"))

        response = session.respond(parse_terminal_message("why should we do this?"))

        self.assertEqual(response.speech, "Runtime response.")
        self.assertEqual(response.face_state, FaceState.SPEAKING)

    def test_session_can_shape_speech_with_voice_profile(self) -> None:
        session = AssistantSession(voice_profile=VoiceProfile(wake_line="Back with you."))

        response = session.respond(parse_terminal_message("blob"))

        self.assertEqual(response.face_state, FaceState.WAKING)
        self.assertEqual(response.speech, "Back with you.")

class FakeRuntime:
    def respond(self, message):  # type: ignore[no-untyped-def]
        return AssistantResponse(
            face_state=FaceState.SPEAKING,
            caption="Runtime",
            speech="Runtime response.",
        )


if __name__ == "__main__":
    unittest.main()
