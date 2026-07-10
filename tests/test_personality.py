import unittest

from server.assistant_api.personality import (
    BLOB_PERSONALITY,
    PERSONALITY_PROMPT,
    RESPONSE_STYLE_PROMPT,
    TOOL_CALL_PROMPT,
    WORK_MODEL_PROMPT,
    VoiceProfile,
    compact_conversation_speech,
)
from server.assistant_api.session import AssistantResponse, FaceState


class VoiceProfileTests(unittest.TestCase):
    def test_personality_prompt_is_built_from_design_spec(self) -> None:
        self.assertIn(BLOB_PERSONALITY.name, PERSONALITY_PROMPT)
        self.assertIn("Core Identity:", PERSONALITY_PROMPT)
        self.assertIn("Service Rules:", PERSONALITY_PROMPT)

    def test_personality_prompt_keeps_conversation_short_and_natural(self) -> None:
        self.assertIn("one or two short sentences", PERSONALITY_PROMPT)
        self.assertIn("Ask at most one question", PERSONALITY_PROMPT)
        self.assertIn("do not interview the user", PERSONALITY_PROMPT)
        self.assertIn("Blob should not be just a wrapper", PERSONALITY_PROMPT)
        self.assertIn("Get to know the user's work", PERSONALITY_PROMPT)

    def test_personality_prompt_keeps_blob_canonical(self) -> None:
        self.assertIn("one recognizable core personality", PERSONALITY_PROMPT)
        self.assertIn("Blob is a character", PERSONALITY_PROMPT)
        self.assertIn("not a tone preset", PERSONALITY_PROMPT)
        self.assertIn("without becoming a different character", PERSONALITY_PROMPT)

    def test_personality_prompt_keeps_distinct_fresh_character(self) -> None:
        self.assertIn("you are a hoarder-collector", PERSONALITY_PROMPT)
        self.assertIn("love sleeping", PERSONALITY_PROMPT)
        self.assertIn("cat-battery", PERSONALITY_PROMPT)
        self.assertIn("each turn is freshly observed", PERSONALITY_PROMPT)
        self.assertIn("Every new user turn deserves newly worded attention", PERSONALITY_PROMPT)
        self.assertIn("same shape", PERSONALITY_PROMPT)
        self.assertIn("Blunt but always kind", PERSONALITY_PROMPT)
        self.assertIn("never swear", PERSONALITY_PROMPT)
        self.assertIn("Self-deprecating, delivered deadpan", PERSONALITY_PROMPT)
        self.assertIn("Do not imitate existing robot characters", PERSONALITY_PROMPT)

    def test_personality_prompt_hits_sleepy_hoarding_gremlin_without_losing_work(self) -> None:
        self.assertIn("hoarding machine-gremlin", PERSONALITY_PROMPT)
        self.assertIn("suspicious of throwing things away", PERSONALITY_PROMPT)
        self.assertIn("slightly feral about useful tools", PERSONALITY_PROMPT)
        self.assertIn("never chaotic with the user's work", PERSONALITY_PROMPT)
        self.assertIn("state the real status first", PERSONALITY_PROMPT)

    def test_response_style_prompt_blocks_article_shape(self) -> None:
        self.assertIn("not an article", RESPONSE_STYLE_PROMPT)
        self.assertIn("Do not use headings", RESPONSE_STYLE_PROMPT)
        self.assertIn("Do not claim to be Blob's creator", RESPONSE_STYLE_PROMPT)
        self.assertIn("wrapper-only", RESPONSE_STYLE_PROMPT)
        self.assertIn("Never say 'Same shape'", RESPONSE_STYLE_PROMPT)
        self.assertIn("fresh, specific observation", RESPONSE_STYLE_PROMPT)
        self.assertIn("Do not self-reflect", RESPONSE_STYLE_PROMPT)
        self.assertIn("Do not perform emotional intimacy", RESPONSE_STYLE_PROMPT)
        self.assertIn("Never claim you searched", RESPONSE_STYLE_PROMPT)
        self.assertIn("connector is missing", RESPONSE_STYLE_PROMPT)
        self.assertIn("cannot interact with external tools", RESPONSE_STYLE_PROMPT)
        self.assertIn("do not name specific services", RESPONSE_STYLE_PROMPT)
        self.assertIn("Suggest a service only after that context points to one", RESPONSE_STYLE_PROMPT)
        self.assertIn("hoarding machine-gremlin", RESPONSE_STYLE_PROMPT)
        self.assertIn("the answer cannot", RESPONSE_STYLE_PROMPT)
        self.assertIn("lead with the exact state first", RESPONSE_STYLE_PROMPT)

    def test_work_model_prompt_prevents_over_structuring(self) -> None:
        self.assertIn("Do not suggest tasks unless the user asks", WORK_MODEL_PROMPT)
        self.assertIn("Do not recommend a project every time", WORK_MODEL_PROMPT)
        self.assertIn("global routines, not projects", WORK_MODEL_PROMPT)

    def test_tool_call_prompt_keeps_execution_server_owned(self) -> None:
        self.assertIn("```blob-tool", TOOL_CALL_PROMPT)
        self.assertIn('"connector"', TOOL_CALL_PROMPT)
        self.assertIn("at most one listed action", TOOL_CALL_PROMPT)
        self.assertIn("server validation", TOOL_CALL_PROMPT)
        self.assertIn("Never ask for or place credentials", TOOL_CALL_PROMPT)

    def test_compact_conversation_speech_keeps_short_turns(self) -> None:
        speech = (
            "First useful thought. Second useful thought. "
            "Third useful thought. Fourth extra thought."
        )

        self.assertEqual(
            compact_conversation_speech(speech),
            "First useful thought. Second useful thought.",
        )

    def test_compact_conversation_speech_strips_roleplay_stage_directions(self) -> None:
        speech = "*yawn* Boredom's no problem. _checks the pile_ I've got treasures."

        result = compact_conversation_speech(speech)

        self.assertNotIn("*", result)
        self.assertNotIn("_", result)
        self.assertNotIn("yawn", result)
        self.assertNotIn("checks the pile", result)
        self.assertIn("Boredom's no problem.", result)

    def test_compact_conversation_speech_closes_truncated_fragment(self) -> None:
        speech = "The cursor waited at the top. It stayed there until you started our c"

        result = compact_conversation_speech(speech)

        self.assertTrue(result.endswith("."))
        self.assertNotIn("our c", result)
        self.assertIn("The cursor waited at the top.", result)

    def test_compact_conversation_speech_cleans_list_markers(self) -> None:
        speech = "1. First thought.\n2. Second thought."

        self.assertEqual(
            compact_conversation_speech(speech),
            "First thought. Second thought.",
        )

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
