import unittest

from assistant_backend.assistant import AssistantSession, FaceState, parse_terminal_message
from assistant_backend.personality import VoiceProfile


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
        from assistant_backend.runtime import AssistantRuntime

        session = AssistantSession(runtime=AssistantRuntime())
        session.respond(parse_terminal_message("blob"))

        response = session.respond(parse_terminal_message("connectors"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("connector.calendar", response.speech)

    def test_session_can_shape_speech_with_voice_profile(self) -> None:
        session = AssistantSession(voice_profile=VoiceProfile(wake_line="Back with you."))

        response = session.respond(parse_terminal_message("blob"))

        self.assertEqual(response.face_state, FaceState.WAKING)
        self.assertEqual(response.speech, "Back with you.")


if __name__ == "__main__":
    unittest.main()
