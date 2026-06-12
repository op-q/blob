import unittest

from server.assistant_api.intent import analyze_intent


class IntentTests(unittest.TestCase):
    def test_detects_calendar_need(self) -> None:
        intent = analyze_intent(
            "Can you schedule a meeting tomorrow?",
            ["calendar", "files", "github"],
        )

        self.assertEqual(intent.likely_services, ("calendar",))

    def test_detects_github_need(self) -> None:
        intent = analyze_intent(
            "Open a GitHub issue for this bug.",
            ["calendar", "files", "github"],
        )

        self.assertEqual(intent.likely_services, ("github",))

    def test_detects_personality_design(self) -> None:
        intent = analyze_intent(
            "I want your personality to be warmer.",
            ["calendar", "files", "github"],
        )

        self.assertTrue(intent.wants_personality_design)


if __name__ == "__main__":
    unittest.main()
