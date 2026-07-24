import unittest

from server.assistant_api.intent import WorkScope, analyze_intent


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

    def test_detects_project_shaped_work(self) -> None:
        intent = analyze_intent(
            "Build the Blob mobile app with GitHub and Supabase.",
            ["calendar", "files", "github"],
        )

        self.assertEqual(intent.work_scope, WorkScope.PROJECT)

    def test_daily_weather_is_global_routine_not_project(self) -> None:
        intent = analyze_intent(
            "Give me the weather every morning.",
            ["calendar", "files", "github"],
        )

        self.assertEqual(intent.work_scope, WorkScope.GLOBAL_ROUTINE)

    def test_mentioning_timers_or_news_is_not_a_routine_request(self) -> None:
        for text in (
            "the app is react native and the hard part is background timers",
            "i read the news today",
            "my alarm clock broke",
        ):
            with self.subTest(text=text):
                intent = analyze_intent(text, ["calendar", "files"])
                self.assertNotEqual(intent.work_scope, WorkScope.GLOBAL_ROUTINE)

    def test_explicit_routine_phrasing_still_routes_to_routines(self) -> None:
        for text in (
            "remind me to stretch at 15:00",
            "set a timer for ten minutes",
            "give me a news briefing every morning",
        ):
            with self.subTest(text=text):
                intent = analyze_intent(text, ["calendar", "files"])
                self.assertEqual(intent.work_scope, WorkScope.GLOBAL_ROUTINE)

    def test_one_shot_weather_is_a_weather_tool_need_not_a_routine(self) -> None:
        intent = analyze_intent(
            "What is the weather in Stockholm?",
            ["weather", "web_search"],
        )

        self.assertEqual(intent.likely_services, ("weather",))
        self.assertEqual(intent.work_scope, WorkScope.STANDALONE)
        self.assertTrue(
            any("Do not recommend a project" in line for line in intent.context_lines())
        )

    def test_task_capture_requires_explicit_task_language(self) -> None:
        intent = analyze_intent(
            "Create task to fix the mobile login screen.",
            ["calendar", "files", "github"],
        )

        self.assertEqual(intent.work_scope, WorkScope.QUEUED_TASK)
        self.assertTrue(intent.explicit_work_capture)

    def test_note_capture_is_detected(self) -> None:
        intent = analyze_intent(
            "Take note that Blob should never swear.",
            ["calendar", "files", "github"],
        )

        self.assertEqual(intent.work_scope, WorkScope.NOTE)
        self.assertTrue(intent.explicit_work_capture)


if __name__ == "__main__":
    unittest.main()
