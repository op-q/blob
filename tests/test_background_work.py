import unittest

from server.assistant_api.background_work import BackgroundWorkManager
from server.assistant_api.session import AssistantResponse, FaceState


class BackgroundWorkManagerTests(unittest.TestCase):
    def test_runs_worker_and_stores_final_response(self) -> None:
        manager = BackgroundWorkManager()

        run = manager.start(
            "do a thing",
            lambda: AssistantResponse(
                face_state=FaceState.DONE,
                caption="Done",
                speech="Did the thing.",
            ),
        )

        final = wait_for_run(manager, run.id)

        self.assertEqual(final.status, "succeeded")
        self.assertIsNotNone(final.response)
        self.assertEqual(final.response.speech, "Did the thing.")
        self.assertEqual(final.events[0].type, "queued")
        self.assertEqual(final.events[-1].type, "succeeded")

    def test_error_response_marks_run_failed(self) -> None:
        manager = BackgroundWorkManager()

        run = manager.start(
            "do a thing",
            lambda: AssistantResponse(
                face_state=FaceState.ERROR,
                caption="Codex failed",
                speech="Codex fell over mid-task.",
            ),
        )

        final = wait_for_run(manager, run.id)

        self.assertEqual(final.status, "failed")
        self.assertEqual(final.error, "Codex fell over mid-task.")
        self.assertEqual(final.events[-1].type, "failed")
        self.assertEqual(final.response.speech, "Codex fell over mid-task.")

    def test_needs_connect_response_marks_run_failed(self) -> None:
        manager = BackgroundWorkManager()

        run = manager.start(
            "ask codex to fix it",
            lambda: AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Connect first",
                speech="Codex is not connected yet.",
                needs_connect="codex_cloud",
            ),
        )

        final = wait_for_run(manager, run.id)

        self.assertEqual(final.status, "failed")
        self.assertIn("codex_cloud connector is not connected", final.error)
        self.assertEqual(final.response.needs_connect, "codex_cloud")

    def test_progress_events_do_not_replace_running_status(self) -> None:
        manager = BackgroundWorkManager()

        run = manager.start_with_progress(
            "do two steps",
            lambda emit: progress_response(emit),
        )

        final = wait_for_run(manager, run.id)

        self.assertEqual(final.status, "succeeded")
        self.assertEqual(
            [event.message for event in final.events if event.type == "progress"],
            ["cycle started: first", "cycle committed abc123: first"],
        )


def wait_for_run(manager: BackgroundWorkManager, run_id: str):
    run = manager.wait(run_id, timeout=2)
    if run is None:
        raise AssertionError("Background run did not finish.")
    return run


def progress_response(emit):  # type: ignore[no-untyped-def]
    emit("cycle started: first")
    emit("cycle committed abc123: first")
    return AssistantResponse(
        face_state=FaceState.DONE,
        caption="Done",
        speech="Did both steps.",
    )


if __name__ == "__main__":
    unittest.main()
