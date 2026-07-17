import sqlite3
import unittest

from server.assistant_api.runtime import AssistantRuntime, parse_project_command
from server.assistant_api.session import TerminalMessage
from server.storage import (
    ConnectorRepository,
    MemoryRepository,
    ProjectNoteRepository,
    ProjectRepository,
    UserRecord,
    UserRepository,
    initialize_database,
)


class ParseProjectCommandTests(unittest.TestCase):
    def test_existing_project_phrases_stay_intact(self) -> None:
        cases = (
            ("enter project X", ("enter", "X")),
            ("create project X", ("create", "X")),
            ("create project called code", ("create", "code")),
            ("new project named Demo", ("create", "Demo")),
            ("what project are we in?", ("current", "")),
            ("use project X", ("enter", "X")),
        )
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(parse_project_command(text, text.lower()), expected)

    def test_exit_to_global_phrases_are_project_commands(self) -> None:
        for text in (
            "leave project",
            "exit project",
            "leave the project",
            "close project",
            "go global",
            "back to global",
        ):
            with self.subTest(text=text):
                self.assertEqual(
                    parse_project_command(text, text.lower()),
                    ("exit", ""),
                )

    def test_add_connector_accepts_current_and_named_project_shapes(self) -> None:
        cases = (
            ("project add connector github", ("add_connector", "github")),
            (
                "project Client Portal add connector codex_cloud",
                ("add_connector", "codex_cloud Client Portal"),
            ),
        )
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(parse_project_command(text, text.lower()), expected)

    def test_natural_create_project(self) -> None:
        cases = (
            ("create a project called code", ("create", "code")),
            ("Make a new project named Demo", ("create", "Demo")),
            ("start a project called blog", ("create", "blog")),
            ("create a project site", ("create", "site")),
            ("create another new project called 'API Docs'", ("create", "API Docs")),
            ('make project named "Client Portal"', ("create", "Client Portal")),
        )
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(parse_project_command(text, text.lower()), expected)

    def test_natural_create_requires_a_name(self) -> None:
        cases = (
            "create a project",
            "make a new project",
            "start another project called",
        )
        for text in cases:
            with self.subTest(text=text):
                self.assertIsNone(parse_project_command(text, text.lower()))

    def test_pronoun_enter_project(self) -> None:
        cases = (
            "enter it",
            "open it",
            "go into that one",
            "enter that project",
            "open the project",
        )
        for text in cases:
            with self.subTest(text=text):
                self.assertEqual(
                    parse_project_command(text, text.lower()), ("enter_last", "")
                )

    def test_pronoun_enter_does_not_match_handshake_phrases(self) -> None:
        cases = (
            "use it",
            "switch to it",
            "use that project",
            "switch to that one",
        )
        for text in cases:
            with self.subTest(text=text):
                self.assertIsNone(parse_project_command(text, text.lower()))

    def test_bare_enter_known_project(self) -> None:
        cases = (
            ("enter code", ("enter", "code")),
            ("open Demo", ("enter", "Demo")),
            ("go into blog", ("enter", "blog")),
            ("switch to site", ("enter", "site")),
            ("use API", ("enter", "API")),
        )
        known_projects = ("code", "demo", "blog", "site", "api")
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(
                    parse_project_command(text, text.lower(), known_projects),
                    expected,
                )

    def test_reserved_project_words_only_match_explicit_enter(self) -> None:
        known_projects = ("codex", "claude", "chatgpt", "github")
        positive_cases = (
            "enter codex",
            "enter claude",
            "enter chatgpt",
            "enter github",
        )
        for text in positive_cases:
            with self.subTest(text=text):
                self.assertEqual(
                    parse_project_command(text, text.lower(), known_projects),
                    ("enter", text.removeprefix("enter ")),
                )

        negative_cases = (
            "use codex",
            "use claude",
            "open github",
            "go into chatgpt",
            "switch to codex",
        )
        for text in negative_cases:
            with self.subTest(text=text):
                self.assertIsNone(
                    parse_project_command(text, text.lower(), known_projects)
                )

    def test_unknown_enter_fallback_only_for_short_enter_names(self) -> None:
        cases = (
            ("enter zzz", ("enter", "zzz")),
            ("enter alpha beta gamma", ("enter", "alpha beta gamma")),
        )
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(parse_project_command(text, text.lower()), expected)

        negative_cases = (
            "enter the whole build of everything",
            "open zzz",
            "go into zzz",
            "switch to zzz",
            "use zzz",
            "use codex",
            "use claude",
            "open github",
        )
        for text in negative_cases:
            with self.subTest(text=text):
                self.assertIsNone(parse_project_command(text, text.lower()))


class ProjectIntentRuntimeTests(unittest.TestCase):
    def _runtime(self) -> AssistantRuntime:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)
        user_repository = UserRepository(connection)
        user_repository.upsert(UserRecord(id="user-1", display_name="O"))
        runtime = AssistantRuntime(
            memory_repository=MemoryRepository(connection),
            memory_user_id="user-1",
            project_repository=ProjectRepository(connection),
            project_note_repository=ProjectNoteRepository(connection),
            project_user_id="user-1",
            user_repository=user_repository,
        )
        ConnectorRepository(connection).seed_from_registry(runtime.service_registry)
        return runtime

    def test_leave_project_beats_name_capture_and_clears_persisted_context(self) -> None:
        runtime = self._runtime()
        runtime.respond(TerminalMessage(text="create project code"))
        runtime.respond(TerminalMessage(text="hi"))

        response = runtime.respond(TerminalMessage(text="leave project"))
        current = runtime.respond(TerminalMessage(text="which project are we in?"))

        self.assertEqual(response.speech, "Back to global — no current project.")
        self.assertIsNone(response.current_project)
        self.assertIsNone(runtime.memory_book.recall_name())
        self.assertFalse(runtime.reflex_state.awaiting_name)
        self.assertIsNone(runtime.user_repository.get_current_project_id("user-1"))
        self.assertIn("No current project", current.speech)
        self.assertIsNone(current.current_project)

    def test_add_connector_targets_current_or_named_project(self) -> None:
        runtime = self._runtime()
        runtime.respond(TerminalMessage(text="create project alpha"))
        runtime.respond(TerminalMessage(text="create project beta"))

        current = runtime.respond(
            TerminalMessage(text="project add connector github")
        )
        named = runtime.respond(
            TerminalMessage(text="project alpha add connector codex_cloud")
        )

        alpha = runtime.project_repository.get_by_name("user-1", "alpha")
        beta = runtime.project_repository.get_by_name("user-1", "beta")
        self.assertEqual(current.speech, 'Added github to project "beta".')
        self.assertEqual(named.speech, 'Added codex_cloud to project "alpha".')
        self.assertEqual(
            [
                row.connector_name
                for row in runtime.project_repository.list_connectors(alpha.id)
            ],
            ["codex_cloud"],
        )
        self.assertEqual(
            [
                row.connector_name
                for row in runtime.project_repository.list_connectors(beta.id)
            ],
            ["github"],
        )

    def test_add_connector_names_unknown_project_truthfully(self) -> None:
        runtime = self._runtime()
        runtime.respond(TerminalMessage(text="create project alpha"))

        response = runtime.respond(
            TerminalMessage(text="project missing add connector github")
        )

        self.assertEqual(response.caption, "Project not found")
        self.assertEqual(response.speech, 'No project named "missing".')

    def test_natural_create_uses_server_project_path(self) -> None:
        runtime = self._runtime()

        response = runtime.respond(TerminalMessage(text="create a project called code"))

        self.assertIn("created", response.speech.lower())
        self.assertEqual(response.current_project, "code")
        self.assertIn(response.response_source, (None, "server"))

    def test_create_project_called_strips_called_from_name(self) -> None:
        runtime = self._runtime()

        response = runtime.respond(TerminalMessage(text="create project called ponchii"))
        projects = runtime.project_repository.list_for_user("user-1")

        self.assertEqual(response.current_project, "ponchii")
        self.assertEqual([project.name for project in projects], ["ponchii"])

    def test_enter_it_reenters_last_project(self) -> None:
        runtime = self._runtime()
        runtime.respond(TerminalMessage(text="create a project called code"))

        response = runtime.respond(TerminalMessage(text="enter it"))

        self.assertIn("Already inside code", response.speech)
        self.assertEqual(response.current_project, "code")
        self.assertIn(response.response_source, (None, "server"))

    def test_enter_it_without_context_asks_which_project(self) -> None:
        runtime = self._runtime()

        response = runtime.respond(TerminalMessage(text="enter it"))

        self.assertIn("Which project", response.speech)
        self.assertIn("enter project", response.speech)
        self.assertIsNone(response.current_project)
        self.assertIn(response.response_source, (None, "server"))

    def test_bare_enter_known_project_switches_current_project(self) -> None:
        runtime = self._runtime()
        runtime.respond(TerminalMessage(text="create project code"))
        runtime.respond(TerminalMessage(text="create project demo"))

        response = runtime.respond(TerminalMessage(text="enter code"))

        self.assertIn("Inside code", response.speech)
        self.assertEqual(response.current_project, "code")
        self.assertIn(response.response_source, (None, "server"))

    def test_short_unknown_enter_reports_missing_project(self) -> None:
        runtime = self._runtime()

        response = runtime.respond(TerminalMessage(text="enter zzz"))

        self.assertIn('No project named "zzz"', response.speech)
        self.assertIn(response.response_source, (None, "server"))

    def test_long_unknown_enter_falls_through_to_model(self) -> None:
        runtime = self._runtime()

        response = runtime.respond(
            TerminalMessage(text="enter the whole build of everything")
        )

        self.assertIsNotNone(response.response_source)
        self.assertTrue(response.response_source.startswith("model:"))

    def test_use_codex_without_project_does_not_hit_project_path(self) -> None:
        runtime = self._runtime()

        response = runtime.respond(TerminalMessage(text="use codex"))

        self.assertNotIn("No project named", response.speech)


class ParseProjectDeleteRenameTests(unittest.TestCase):
    def test_delete_phrases(self) -> None:
        cases = (
            ("delete project demo", ("delete", "demo")),
            ("remove project demo", ("delete", "demo")),
            ("delete all", ("delete_all", "")),
            ("delete all projects", ("delete_all", "")),
            ("delete all my projects", ("delete_all", "")),
            ("delete everything", ("delete_all", "")),
            ("delete it", ("delete_current", "")),
            ("delete this project", ("delete_current", "")),
        )
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(parse_project_command(text, text.lower()), expected)

    def test_rename_phrases(self) -> None:
        cases = (
            ("rename project demo to demo2", ("rename", "demo\ndemo2")),
            ("rename the project demo to demo2", ("rename", "demo\ndemo2")),
            ("rename it to demo2", ("rename", "\ndemo2")),
            ("rename this project to demo2", ("rename", "\ndemo2")),
            ("rename project to demo2", ("rename", "\ndemo2")),
        )
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(parse_project_command(text, text.lower()), expected)

    def test_garbage_name_leads_are_stripped_on_create(self) -> None:
        cases = (
            ("create a project thats called ponchii", ("create", "ponchii")),
            ("create a project that's called ponchii", ("create", "ponchii")),
            ("create a project called ponchii", ("create", "ponchii")),
        )
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(parse_project_command(text, text.lower()), expected)


class ProjectLifecycleRuntimeTests(unittest.TestCase):
    def _runtime(self) -> AssistantRuntime:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        initialize_database(connection)
        self.addCleanup(connection.close)
        user_repository = UserRepository(connection)
        user_repository.upsert(UserRecord(id="user-1", display_name="O"))
        runtime = AssistantRuntime(
            memory_repository=MemoryRepository(connection),
            memory_user_id="user-1",
            project_repository=ProjectRepository(connection),
            project_note_repository=ProjectNoteRepository(connection),
            project_user_id="user-1",
            user_repository=user_repository,
        )
        ConnectorRepository(connection).seed_from_registry(runtime.service_registry)
        return runtime

    def test_delete_all_asks_names_targets_and_deletes_on_yes(self) -> None:
        runtime = self._runtime()
        runtime.respond(TerminalMessage(text="create project alpha"))
        runtime.respond(TerminalMessage(text="create project beta"))

        asked = runtime.respond(TerminalMessage(text="delete all"))
        confirmed = runtime.respond(TerminalMessage(text="yes"))
        listing = runtime.respond(TerminalMessage(text="list my projects"))

        self.assertIn("alpha", asked.content or "")
        self.assertIn("beta", asked.content or "")
        self.assertIn("2 projects gone", confirmed.speech)
        self.assertIn("Nothing in the project pile", listing.speech)
        self.assertIsNone(runtime.current_project())
        self.assertIsNone(runtime.user_repository.get_current_project_id("user-1"))

    def test_delete_declined_keeps_projects(self) -> None:
        runtime = self._runtime()
        runtime.respond(TerminalMessage(text="create project alpha"))

        runtime.respond(TerminalMessage(text="delete project alpha"))
        declined = runtime.respond(TerminalMessage(text="no"))
        listing = runtime.respond(TerminalMessage(text="list my projects"))

        self.assertIn("Nothing deleted", declined.speech)
        self.assertIn("alpha", listing.content or "")

    def test_unrelated_reply_cancels_pending_deletion(self) -> None:
        runtime = self._runtime()
        runtime.respond(TerminalMessage(text="create project alpha"))

        runtime.respond(TerminalMessage(text="delete project alpha"))
        runtime.respond(TerminalMessage(text="list my projects"))
        late_yes = runtime.respond(TerminalMessage(text="yes"))
        listing = runtime.respond(TerminalMessage(text="list my projects"))

        self.assertNotIn("gone from the pile", late_yes.speech)
        self.assertIn("alpha", listing.content or "")

    def test_delete_unknown_project_reports_missing(self) -> None:
        runtime = self._runtime()
        runtime.respond(TerminalMessage(text="create project alpha"))

        response = runtime.respond(TerminalMessage(text="delete project zzz"))

        self.assertIn('No project named "zzz"', response.speech)

    def test_rename_current_and_named_project(self) -> None:
        runtime = self._runtime()
        runtime.respond(TerminalMessage(text="create project demo"))

        renamed = runtime.respond(TerminalMessage(text="rename it to demo2"))
        named = runtime.respond(TerminalMessage(text="rename project demo2 to demo3"))
        listing = runtime.respond(TerminalMessage(text="list my projects"))

        self.assertIn('Renamed "demo" to "demo2"', renamed.speech)
        self.assertIn('Renamed "demo2" to "demo3"', named.speech)
        self.assertIn("demo3", listing.content or "")
        self.assertNotIn("demo2\n", (listing.content or "") + "\n")

    def test_rename_refuses_taken_name(self) -> None:
        runtime = self._runtime()
        runtime.respond(TerminalMessage(text="create project alpha"))
        runtime.respond(TerminalMessage(text="create project beta"))

        response = runtime.respond(TerminalMessage(text="rename project alpha to beta"))

        self.assertIn("already a project named", response.speech)


if __name__ == "__main__":
    unittest.main()
