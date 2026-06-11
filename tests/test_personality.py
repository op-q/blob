import unittest

from assistant_backend.assistant import AssistantResponse, FaceState
from assistant_backend.personality import VoiceProfile


class VoiceProfileTests(unittest.TestCase):
    def test_voice_profile_shapes_waking_response(self) -> None:
        profile = VoiceProfile(wake_line="Back with you.")

        response = profile.shape(
            AssistantResponse(
                face_state=FaceState.WAKING,
                caption="Waking",
                speech="I am awake.",
            )
        )

        self.assertEqual(response.speech, "Back with you.")

    def test_voice_profile_adds_acknowledgement_to_focused_responses(self) -> None:
        profile = VoiceProfile(acknowledgement="Got it.")

        response = profile.shape(
            AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Connectors",
                speech="connector.calendar",
            )
        )

        self.assertEqual(response.speech, "Got it. connector.calendar")

    def test_voice_profile_adds_uncertainty_to_confused_responses(self) -> None:
        profile = VoiceProfile(uncertainty_prefix="I cannot see that yet.")

        response = profile.shape(
            AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Missing",
                speech='No connector named "slack".',
            )
        )

        self.assertEqual(
            response.speech,
            'I cannot see that yet. No connector named "slack".',
        )


if __name__ == "__main__":
    unittest.main()
