import unittest

from server.assistant_api.live import LiveSessionManager
from server.assistant_api.session import AssistantResponse, FaceState


class LiveSessionTests(unittest.TestCase):
    def test_created_live_session_starts_sleeping_with_mic_closed(self) -> None:
        manager = LiveSessionManager(runtime_factory=FakeRuntime)
        session = manager.create(session_id="live-1")

        events = session.opening_events()

        self.assertEqual(session.id, "live-1")
        self.assertFalse(session.assistant_session.awake)
        self.assertEqual(events[0].type, "session.created")
        self.assertEqual(events[0].payload["mic_open"], False)
        self.assertEqual(event_payload(events, "face_state.changed")["face_state"], "sleeping")

    def test_wake_event_opens_mic_and_starts_listening(self) -> None:
        manager = LiveSessionManager(runtime_factory=FakeRuntime)
        session = manager.create(session_id="live-1")

        events = session.handle_client_event({"type": "session.wake"})

        self.assertTrue(session.assistant_session.awake)
        self.assertIn("session.awake", event_types(events))
        self.assertIn("listening.started", event_types(events))
        self.assertEqual(
            event_payload(events, "assistant.response")["speech"],
            "Mn. Morning already? I was three naps deep.",
        )

    def test_proactive_response_uses_normal_face_and_response_events(self) -> None:
        manager = LiveSessionManager(runtime_factory=FakeRuntime)
        session = manager.create(session_id="live-1")
        session.handle_client_event({"type": "session.wake"})
        response = AssistantResponse(
            face_state=FaceState.SPEAKING,
            caption="Reminder",
            speech="Reminder, right on time: stretch.",
        )

        events = session.proactive_response_events(response)

        self.assertEqual(event_types(events), ["face_state.changed", "assistant.response"])
        self.assertEqual(
            event_payload(events, "assistant.response")["speech"],
            "Reminder, right on time: stretch.",
        )
        self.assertIn("response_source", event_payload(events, "assistant.response"))
        self.assertTrue(event_payload(events, "assistant.response")["mic_open"])

    def test_final_transcript_routes_to_runtime_while_mic_stays_open(self) -> None:
        runtime = FakeRuntime()
        manager = LiveSessionManager(runtime_factory=lambda: runtime)
        session = manager.create(session_id="live-1")
        session.handle_client_event({"type": "session.wake"})

        events = session.handle_client_event(
            {
                "type": "transcript.final",
                "payload": {
                    "text": "help me plan this",
                },
            }
        )

        self.assertEqual(runtime.messages, [("help me plan this", "voice")])
        self.assertEqual(event_types(events)[0], "transcript.accepted")
        self.assertIn("listening.started", event_types(events))
        self.assertEqual(
            event_payload(events, "assistant.response")["speech"],
            "Runtime response.",
        )
        self.assertTrue(event_payload(events, "assistant.response")["mic_open"])

    def test_sleep_transcript_closes_mic_immediately(self) -> None:
        manager = LiveSessionManager(runtime_factory=FakeRuntime)
        session = manager.create(session_id="live-1")
        session.handle_client_event({"type": "session.wake"})

        events = session.handle_client_event(
            {
                "type": "transcript.final",
                "text": "sleep",
            }
        )

        self.assertFalse(session.assistant_session.awake)
        self.assertIn("session.sleeping", event_types(events))
        self.assertIn("listening.stopped", event_types(events))
        self.assertFalse(event_payload(events, "assistant.response")["mic_open"])

    def test_audio_chunk_is_accepted_without_claiming_transcription(self) -> None:
        manager = LiveSessionManager(runtime_factory=FakeRuntime)
        session = manager.create(session_id="live-1")
        session.handle_client_event({"type": "session.wake"})

        events = session.handle_client_event(
            {
                "type": "audio.chunk",
                "payload": {
                    "pcm": "abcdef",
                },
            }
        )

        payload = event_payload(events, "audio.chunk.received")
        self.assertEqual(payload["bytes"], 6)
        self.assertEqual(payload["stt_status"], "not_configured")
        self.assertTrue(payload["mic_open"])

    def test_backchannel_does_not_interrupt_assistant_speech(self) -> None:
        runtime = FakeRuntime()
        manager = LiveSessionManager(runtime_factory=lambda: runtime)
        session = manager.create(session_id="live-1")
        session.handle_client_event({"type": "session.wake"})
        session.handle_client_event({"type": "assistant.speech.started"})

        events = session.handle_client_event(
            {
                "type": "transcript.partial",
                "payload": {
                    "text": "yeah",
                    "duration_ms": 900,
                },
            }
        )

        self.assertEqual(runtime.messages, [])
        self.assertEqual(event_types(events), ["backchannel.accepted"])
        self.assertTrue(session.turn_manager.assistant_speaking)

    def test_possible_interruption_ducks_without_cancelling(self) -> None:
        runtime = FakeRuntime()
        manager = LiveSessionManager(runtime_factory=lambda: runtime)
        session = manager.create(session_id="live-1")
        session.handle_client_event({"type": "session.wake"})
        session.handle_client_event({"type": "assistant.speech.started"})

        events = session.handle_client_event(
            {
                "type": "transcript.partial",
                "payload": {
                    "text": "I think",
                    "duration_ms": 650,
                },
            }
        )

        self.assertEqual(runtime.messages, [])
        self.assertEqual(event_types(events), ["barge_in.candidate", "assistant.speech.duck"])
        self.assertTrue(session.turn_manager.assistant_speaking)
        self.assertTrue(session.turn_manager.assistant_ducked)

    def test_interrupt_phrase_cancels_assistant_without_routing_partial(self) -> None:
        runtime = FakeRuntime()
        manager = LiveSessionManager(runtime_factory=lambda: runtime)
        session = manager.create(session_id="live-1")
        session.handle_client_event({"type": "session.wake"})
        session.handle_client_event({"type": "assistant.speech.started"})

        events = session.handle_client_event(
            {
                "type": "transcript.partial",
                "payload": {
                    "text": "wait",
                    "duration_ms": 150,
                },
            }
        )

        self.assertEqual(runtime.messages, [])
        self.assertEqual(event_types(events), ["barge_in.confirmed", "assistant.speech.cancel"])
        self.assertFalse(session.turn_manager.assistant_speaking)

    def test_final_overlap_cancels_assistant_and_routes_user_turn(self) -> None:
        runtime = FakeRuntime()
        manager = LiveSessionManager(runtime_factory=lambda: runtime)
        session = manager.create(session_id="live-1")
        session.handle_client_event({"type": "session.wake"})
        session.handle_client_event({"type": "assistant.speech.started"})

        events = session.handle_client_event(
            {
                "type": "transcript.final",
                "payload": {
                    "text": "actually use websocket",
                    "duration_ms": 950,
                },
            }
        )

        self.assertEqual(runtime.messages, [("actually use websocket", "voice")])
        self.assertEqual(event_types(events)[0:2], ["barge_in.confirmed", "assistant.speech.cancel"])
        self.assertIn("assistant.response", event_types(events))
        self.assertFalse(session.turn_manager.assistant_speaking)

    def test_interrupt_only_final_yields_without_runtime_response(self) -> None:
        runtime = FakeRuntime()
        manager = LiveSessionManager(runtime_factory=lambda: runtime)
        session = manager.create(session_id="live-1")
        session.handle_client_event({"type": "session.wake"})
        session.handle_client_event({"type": "assistant.speech.started"})

        events = session.handle_client_event(
            {
                "type": "transcript.final",
                "payload": {
                    "text": "wait",
                    "duration_ms": 120,
                },
            }
        )

        self.assertEqual(runtime.messages, [])
        self.assertEqual(
            event_types(events),
            ["barge_in.confirmed", "assistant.speech.cancel", "listening.started"],
        )
        self.assertFalse(session.turn_manager.assistant_speaking)

    def test_live_session_manager_prunes_expired_sessions(self) -> None:
        now = {"value": 100.0}
        manager = LiveSessionManager(
            runtime_factory=FakeRuntime,
            ttl_seconds=10,
            clock=lambda: now["value"],
        )
        manager.create(session_id="live-1")

        now["value"] = 111.0

        self.assertIsNone(manager.get("live-1"))
        self.assertEqual(manager.sessions, {})

    def test_live_session_manager_discards_oldest_when_full(self) -> None:
        now = {"value": 100.0}
        manager = LiveSessionManager(
            runtime_factory=FakeRuntime,
            max_sessions=1,
            clock=lambda: now["value"],
        )
        manager.create(session_id="live-1")

        now["value"] = 101.0
        manager.create(session_id="live-2")

        self.assertIsNone(manager.get("live-1"))
        self.assertIsNotNone(manager.get("live-2"))


class FakeRuntime:
    def __init__(self) -> None:
        self.messages: list[tuple[str, str]] = []

    def respond(self, message):  # type: ignore[no-untyped-def]
        self.messages.append((message.text, message.mode))
        return AssistantResponse(
            face_state=FaceState.SPEAKING,
            caption="Runtime",
            speech="Runtime response.",
        )


def event_types(events):  # type: ignore[no-untyped-def]
    return [event.type for event in events]


def event_payload(events, event_type):  # type: ignore[no-untyped-def]
    for event in events:
        if event.type == event_type:
            return event.payload

    raise AssertionError(f"Missing event type: {event_type}")


if __name__ == "__main__":
    unittest.main()
