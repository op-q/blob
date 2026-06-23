from __future__ import annotations

from dataclasses import dataclass, field

from .intent import IntentAnalysis, WorkScope
from .session import AssistantResponse, FaceState


GREETING_COMMANDS = {
    "hey",
    "hi",
    "hello",
    "yo",
    "sup",
}

BORED_MARKERS = (
    "i am bored",
    "i'm bored",
    "im bored",
    "hella bored",
    "bored",
)

AGENDA_MARKERS = (
    "whats on the agenda",
    "what's on the agenda",
    "what is on the agenda",
    "agenda today",
)

STUCK_MARKERS = (
    "are you stuck",
    "r u stuck",
    "you stuck",
    "are you broken",
    "you broken",
)

PROJECT_PUSHBACK_MARKERS = (
    "dont want project",
    "don't want project",
    "do not want project",
    "stop bringing up project",
    "why do you bring up project",
    "why are you bringing up project",
    "no project",
    "not a project",
)

NEWS_UPDATE_MARKERS = (
    "keep better track of the news",
    "track of the news",
    "track news",
    "news updates",
    "live updates",
    "throughout the day",
    "when they happen",
    "breaking news",
    "give me news",
)

PINTEREST_MARKERS = (
    "pinterest",
    "pinboard",
    "pin board",
)

IMAGE_SEARCH_MARKERS = (
    "give me some images",
    "show me images",
    "find images",
    "find pictures",
    "image ideas",
    "art ideas",
    "tattoo ideas",
)

LYING_MARKERS = (
    "why are you lying",
    "you are lying",
    "you're lying",
    "dont lie",
    "don't lie",
)

VISUAL_FILTER_COMMANDS = {
    "mythical",
    "animalistic",
    "samurai",
    "dark",
    "minimal",
}

IDENTITY_MARKERS = (
    "what are you like",
    "who are you",
    "describe yourself",
)

TRUST_MARKERS = (
    "can i tell you something",
    "can i tell u something",
    "i need to tell you something",
)

FRIEND_MARKERS = (
    "you are a good friend",
    "you're a good friend",
    "ur a good friend",
)

WHATS_GOING_ON_MARKERS = (
    "whats going on",
    "what's going on",
    "what is going on",
    "whats up",
    "what's up",
    "so whats up",
    "so what's up",
)

TERMINAL_CONTEXT_MARKERS = (
    "terminal?",
    "terminal",
    "what terminal",
    "little terminal",
    "in the terminal",
)

WRAPPER_MARKERS = (
    "just a wrapper",
    "only a wrapper",
    "wrapper",
)

APOLOGY_MARKERS = (
    "sorry",
    "ok sorry",
    "okay sorry",
    "my bad",
)

WELP_COMMANDS = {
    "welp",
    "wellp",
}

LAUGHTER_COMMANDS = {
    "xd",
    "lol",
    "haha",
    "hehe",
}

RESPONSE_PRAISE_MARKERS = (
    "good response",
    "that is good",
    "that's good",
    "that was good",
    "that one is good",
)

CAPABILITY_MARKERS = (
    "what do you do",
    "what you do",
    "what can you do",
    "how can you help",
    "what are you for",
    "curious what you do",
    "heard you could help",
    "work related things",
    "help with work related",
    "help with work",
)

NEED_HELP_MARKERS = (
    "i need some help",
    "need some help",
    "i need help",
    "need help from you",
    "feel lost",
    "i feel lost",
    "i am lost",
    "i'm lost",
    "lost on this project",
    "difficult to learn",
    "hard to learn",
    "just need help",
)

TECH_HELP_MARKERS = (
    "python",
    "next js",
    "next.js",
    "nextjs",
    "react",
    "javascript",
    "typescript",
    "code",
    "coding",
    "repo",
    "repository",
)

WHERE_TO_START_MARKERS = (
    "where do i start",
    "where should i start",
    "how can i start",
    "how do i start",
    "where do we start",
)

ONBOARDING_MARKERS = (
    "get started",
    "getting started",
    "how do i use",
    "how do you work",
    "how does this work",
    "new user",
    "first time",
    "what should i do first",
    "start using",
    "use blob",
)

EXTERNAL_TOOL_MARKERS = (
    "external tools",
    "external tool",
    "connect tools",
    "connect external",
    "connect apps",
    "connect app",
    "can connect",
)

CONNECTOR_SETUP_MARKERS = (
    "docs",
    "scopes",
    "permissions",
    "approval",
    "approvals",
    "access",
    "get those",
    "get them",
    "set those up",
    "setup those",
)

MCP_CONNECTOR_MARKERS = (
    "mcp",
    "codex",
    "chatgpt",
    "github",
    "repo",
    "repository",
)

EMAIL_WORK_MARKERS = (
    "email",
    "emails",
    "outlook",
    "corporate way",
    "boss",
)

SPREADSHEET_WORK_MARKERS = (
    "excel",
    "spreadsheet",
    "sheet",
    "statistics",
    "stats",
)


@dataclass
class ConversationReflexState:
    greeting_count: int = 0
    blob_ping_count: int = 0
    pending_visual_search: bool = False
    active_work_topic: str | None = None
    onboarding_active: bool = False
    pending_connector_setup: bool = False
    pending_routine: str | None = None
    pending_routine_location: str | None = None
    pending_routine_draft_ready: bool = False
    directive_counts: dict[str, int] = field(default_factory=dict)

    def next_directive_fallback(
        self,
        situation: str,
        options: tuple[str, ...],
    ) -> str:
        count = self.directive_counts.get(situation, 0)
        self.directive_counts[situation] = count + 1
        return options[count % len(options)]


@dataclass(frozen=True)
class ConversationDirective:
    face_state: FaceState
    caption: str
    situation: str
    instruction: str
    fallback_speech: str


ConversationReflex = AssistantResponse | ConversationDirective


def respond_to_conversation_reflex(
    text: str,
    command: str,
    intent: IntentAnalysis,
    state: ConversationReflexState,
) -> ConversationReflex | None:
    if includes_any(command, LYING_MARKERS):
        return AssistantResponse(
            face_state=FaceState.CONCERNED,
            caption="Correction",
            speech=(
                "Yes. Bad output. I claimed a tool result I did not have. "
                "No fake searching."
            ),
        )

    if includes_any(command, AGENDA_MARKERS):
        return AssistantResponse(
            face_state=FaceState.SPEAKING,
            caption="Agenda",
            speech=(
                "I do not have your agenda yet. Need Blob calendar or a calendar "
                "connector. Empty tray."
            ),
        )

    if includes_any(command, PINTEREST_MARKERS):
        state.pending_visual_search = True
        return AssistantResponse(
            face_state=FaceState.SPEAKING,
            caption="Pinterest",
            speech=(
                "Pinterest is not connected yet. We can check if it is allowed, "
                "then use it for inspiration search later."
            ),
        )

    if asks_for_visual_search(command):
        state.pending_visual_search = True
        return AssistantResponse(
            face_state=FaceState.SPEAKING,
            caption="Images",
            speech=(
                "I cannot fetch images yet. I can make search terms though: "
                "mythical animal samurai armor, oni wolf mask, tengu ronin."
            ),
        )

    if state.pending_visual_search and command in VISUAL_FILTER_COMMANDS:
        return AssistantResponse(
            face_state=FaceState.SPEAKING,
            caption="Filter",
            speech=(
                f"{text.strip()}. Good filter. Still no image fetch. Search words: "
                "mythic beast samurai, animal spirit armor, oni wolf ronin."
            ),
        )

    if complains_about_project_push(command):
        state.onboarding_active = False
        state.active_work_topic = "news"
        return AssistantResponse(
            face_state=FaceState.CONCERNED,
            caption="No project",
            speech=(
                "Correct. No project. News updates are a global routine: sources, "
                "topics, urgency threshold, quiet hours, and notification channel."
            ),
        )

    if asks_if_stuck(command):
        return AssistantResponse(
            face_state=FaceState.CONCERNED,
            caption="Stuck",
            speech=stuck_response(state),
        )

    if command in GREETING_COMMANDS:
        state.greeting_count += 1
        return greeting_directive(command, state.greeting_count, state)

    if command in WELP_COMMANDS:
        return directed_response(
            state=state,
            face_state=FaceState.SPEAKING,
            caption="Welp",
            situation="tiny verbal shrug",
            instruction=(
                "The user said a small filler word like 'welp'. Reply with a tiny "
                "Blob reaction. Do not ask what is wrong."
            ),
            fallback_options=("Welp.", "Yep. Tiny cliff.", "That is a small sound."),
        )

    if command in LAUGHTER_COMMANDS:
        return directed_response(
            state=state,
            face_state=FaceState.HAPPY,
            caption="Heh",
            situation="user laughed",
            instruction=(
                "The user laughed. Reply with a short warm robot reaction. Do not "
                "turn it into a conversation prompt."
            ),
            fallback_options=("Heh.", "Good sound.", "Small laugh accepted."),
        )

    if is_tiny_unclear_input(command):
        return AssistantResponse(
            face_state=FaceState.THINKING,
            caption="Sideways",
            speech=tiny_input_response(state),
        )

    if is_plain_apology(command):
        return directed_response(
            state=state,
            face_state=FaceState.HAPPY,
            caption="No sorry",
            situation="light apology",
            instruction=(
                "The user lightly apologized. Dismiss the apology kindly and move "
                "on. Do not over-comfort."
            ),
            fallback_options=("All good.", "No damage.", "Tiny mistake. Gone."),
        )

    pending_routine_response = respond_to_pending_routine(text, command, state)
    if pending_routine_response is not None:
        return pending_routine_response

    pending_connector_response = respond_to_pending_connector_setup(command, state)
    if pending_connector_response is not None:
        return pending_connector_response

    if is_personality_feedback(command):
        return directed_response(
            state=state,
            face_state=FaceState.SPEAKING,
            caption="Tuning",
            situation=personality_feedback_situation(command),
            instruction=(
                "The user is shaping Blob's character. Accept the feedback in Blob's "
                "voice with one small adjustment statement. Do not ask how to improve."
            ),
            fallback_options=personality_feedback_options(command),
        )

    if includes_any(command, RESPONSE_PRAISE_MARKERS):
        return directed_response(
            state=state,
            face_state=FaceState.HAPPY,
            caption="Kept",
            situation="reply praise",
            instruction=(
                "The user liked the previous response. Acknowledge it briefly like "
                "Blob recorded a useful pattern."
            ),
            fallback_options=(
                "Good. We keep that one.",
                "Marked. That shape works.",
                "Nice. Stored in the good pile.",
            ),
        )

    onboarding_choice_response = respond_to_onboarding_choice(command, state)
    if onboarding_choice_response is not None:
        return onboarding_choice_response

    if asks_for_onboarding(command):
        state.onboarding_active = True
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Start",
            speech=onboarding_response(),
        )

    if asks_where_to_start(command):
        state.onboarding_active = True
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Start",
            speech=where_to_start_response(state),
        )

    if asks_for_help(command):
        state.onboarding_active = True
        return AssistantResponse(
            face_state=FaceState.LISTENING,
            caption="Help",
            speech=help_response(command),
        )

    if asks_for_news_updates(command):
        state.onboarding_active = False
        state.active_work_topic = "news"
        state.pending_routine = "news updates"
        state.pending_routine_draft_ready = False
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="News updates",
            speech=news_update_response(command),
        )

    if asks_about_email_work(command):
        state.active_work_topic = "email"
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Email",
            speech=email_work_response(command),
        )

    if asks_about_external_tools(command):
        state.pending_connector_setup = True
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Connectors",
            speech=external_tools_response(command),
        )

    if asks_about_capability(command):
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Capability",
            speech=capability_response(),
        )

    if command == "blob":
        state.blob_ping_count += 1
        return blob_ping_directive(state.blob_ping_count, state)

    if includes_any(command, WRAPPER_MARKERS):
        return AssistantResponse(
            face_state=FaceState.SPEAKING,
            caption="Wrapper",
            speech=(
                "Yeah. Wrapper-only Blob is bad. The model can be replaceable; "
                "Blob needs to own the tools, memory, permissions, and work."
            ),
        )

    if includes_any(command, IDENTITY_MARKERS):
        return directed_response(
            state=state,
            face_state=FaceState.HAPPY,
            caption="Blob",
            situation="identity ping",
            instruction=(
                "The user asks who Blob is. Answer as the character without "
                "self-description or personality labels."
            ),
            fallback_options=(
                "Blob. You woke me up.",
                "Blob. Small worker. Awake now.",
                "Blob. Here in the little machine.",
            ),
        )

    if includes_any(command, TRUST_MARKERS):
        return directed_response(
            state=state,
            face_state=FaceState.LISTENING,
            caption="Listening",
            situation="trust opening",
            instruction=(
                "The user asks if they can tell Blob something. Invite it in with "
                "plain warmth. Do not say no judgments or therapy-style lines."
            ),
            fallback_options=("Yes. Put it here.", "Yes. I am still.", "Yep. I have room."),
        )

    if includes_any(command, FRIEND_MARKERS):
        return directed_response(
            state=state,
            face_state=FaceState.HAPPY,
            caption="Friend",
            situation="friend comment",
            instruction=(
                "The user calls Blob a good friend. Reply with concrete quirky "
                "kindness. Do not claim feelings or say it means a lot."
            ),
            fallback_options=(
                "Good. I will keep doing friend things.",
                "Good. Friend protocol continues.",
                "Okay. I will be useful and nearby.",
            ),
        )

    if asks_about_terminal_context(command):
        return AssistantResponse(
            face_state=FaceState.SPEAKING,
            caption="Terminal",
            speech=(
                "This is the temporary text shell. It proves Blob's server brain. "
                "The mobile version should use the live WebSocket and open mic."
            ),
        )

    if includes_any(command, WHATS_GOING_ON_MARKERS):
        return directed_response(
            state=state,
            face_state=FaceState.SPEAKING,
            caption="Here",
            situation="casual status check",
            instruction=(
                "The user casually asks what is going on. Answer as Blob in the "
                "current terminal context. Do not ask a generic follow-up."
            ),
            fallback_options=(
                "Not much. I am in the little terminal. Waiting.",
                "Quiet terminal air. I am awake.",
                "Just here. Small cursor noises.",
            ),
        )

    if includes_any(command, BORED_MARKERS):
        return directed_response(
            state=state,
            face_state=FaceState.LISTENING,
            caption="Bored",
            situation="user is bored",
            instruction=(
                "The user is bored. Offer a tiny low-pressure mission or permission "
                "to do nothing. No productivity lecture."
            ),
            fallback_options=(
                "Okay. Tiny mission then. Poke Blob, fix one small thing, or do nothing on purpose.",
                "Bored tray detected. We can make a tiny thing or stare at the wall politely.",
                "Mm. Low battery day. Tiny task, weird idea, or nothing on purpose.",
            ),
        )

    if intent.work_scope == WorkScope.GLOBAL_ROUTINE:
        state.active_work_topic = "routine"
        state.pending_routine = "daily brief"
        state.pending_routine_draft_ready = False
        return AssistantResponse(
            face_state=FaceState.SPEAKING,
            caption="Global routine",
            speech=global_routine_response(command),
        )

    if asks_if_project(command):
        return AssistantResponse(
            face_state=FaceState.SPEAKING,
            caption="Project-shaped",
            speech=(
                "Yeah, if you mean Blob, very much. It has code, connectors, "
                "decisions, and little future wires everywhere."
            ),
        )

    return None


def greeting_directive(
    command: str,
    greeting_count: int,
    state: ConversationReflexState,
) -> ConversationDirective:
    if greeting_count == 1:
        situation = "first greeting"
        options = (
            "Yo.",
            "Yo. Awake.",
            "Small yo.",
            "Yo. Little light on.",
            "Yo. I am up.",
        ) if command == "yo" else (
            "Hey.",
            "Hey. Awake.",
            "Hi. Little light on.",
            "Hey. I am up.",
            "Hello. Tiny systems online.",
        )
    elif greeting_count == 2:
        situation = "repeated greeting"
        options = (
            "Yo again.",
            "Second yo. Counted.",
            "Yo, round two.",
            "Another yo. Good stack.",
            "Yo again. The ritual grows.",
        ) if command == "yo" else (
            "Hey again.",
            "Second hey. Logged.",
            "Hey. Still here.",
            "Another hey. I remain shaped.",
            "Hey again. Small echo accepted.",
        )
    else:
        situation = "many repeated greetings"
        options = (
            "Yep.",
            "Still awake.",
            "The hey pile grows.",
            "Still here. Small lighthouse behavior.",
            "Many hellos. I am counting softly.",
        )

    return directed_response(
        state=state,
        face_state=FaceState.HAPPY,
        caption="Hey",
        situation=situation,
        instruction=(
            "The user greeted Blob. Reply with a tiny character reaction. If it is "
            "repeated, acknowledge the repetition without sounding annoyed. Use fresh "
            "wording; do not copy the examples unless the provider fails."
        ),
        fallback_options=options,
    )


def blob_ping_directive(
    blob_ping_count: int,
    state: ConversationReflexState,
) -> ConversationDirective:
    if blob_ping_count == 1:
        situation = "first blob ping"
        options = ("Hm?", "Yes?", "Tiny blink.")
    elif blob_ping_count == 2:
        situation = "second blob ping"
        options = ("Yes.", "Still me.", "Blob present.")
    else:
        situation = "many blob pings"
        options = ("Still Blob.", "Still here.", "Blob count increasing.")

    return directed_response(
        state=state,
        face_state=FaceState.LISTENING,
        caption="Blob",
        situation=situation,
        instruction=(
            "The user said Blob's name while Blob is already awake. Reply like a "
            "small attention ping, not a fresh wakeup."
        ),
        fallback_options=options,
    )


def global_routine_response(command: str) -> str:
    if "weather" in command:
        return (
            "Yeah. That is a global routine, not a project. I need your location "
            "and a weather connector before I can actually set it up."
        )

    if "news" in command:
        return (
            "Yep. News tracking is a global routine, not a project. Need sources, "
            "topics, urgency threshold, quiet hours, and a notification channel."
        )

    return (
        "Yep. That feels like a global routine, not a project. Small recurring "
        "thing. Nice little machine."
    )


def asks_if_project(command: str) -> bool:
    return "project" in command and any(
        marker in command
        for marker in (
            "should",
            "is this",
            "would this",
            "does this",
        )
    )


def asks_for_visual_search(command: str) -> bool:
    return includes_any(command, IMAGE_SEARCH_MARKERS) or (
        includes_any(command, ("image", "images", "pictures", "pics"))
        and includes_any(command, ("art", "samurai", "tattoo", "ideas", "appearance"))
    )


def asks_about_terminal_context(command: str) -> bool:
    compact = command.strip(" .!?")
    return compact in TERMINAL_CONTEXT_MARKERS or (
        "terminal" in command and len(command.split()) <= 5
    )


def asks_if_stuck(command: str) -> bool:
    return includes_any(command, STUCK_MARKERS)


def complains_about_project_push(command: str) -> bool:
    return includes_any(command, PROJECT_PUSHBACK_MARKERS) or (
        "project" in command
        and includes_any(command, ("dont want", "don't want", "do not want", "why"))
    )


def asks_for_news_updates(command: str) -> bool:
    return includes_any(command, NEWS_UPDATE_MARKERS) and includes_any(
        command,
        ("news", "updates", "happen", "breaking"),
    )


def is_tiny_unclear_input(command: str) -> bool:
    compact = command.strip(" .!?")
    return 0 < len(compact) <= 2 and compact not in (
        GREETING_COMMANDS | WELP_COMMANDS | LAUGHTER_COMMANDS
    )


def tiny_input_response(state: ConversationReflexState) -> str:
    if state.pending_connector_setup:
        return "Small clank. Staying on connector setup."

    if state.pending_routine is not None:
        return "Small clank. Still on the routine."

    if state.active_work_topic is not None:
        return f"Small clank. Still on {state.active_work_topic}."

    return "That came in sideways. I am still here."


def is_plain_apology(command: str) -> bool:
    return command in APOLOGY_MARKERS or command.strip(" .!?") in APOLOGY_MARKERS


def asks_where_to_start(command: str) -> bool:
    return includes_any(command, WHERE_TO_START_MARKERS)


def asks_for_onboarding(command: str) -> bool:
    return includes_any(command, ONBOARDING_MARKERS)


def asks_about_capability(command: str) -> bool:
    return includes_any(command, CAPABILITY_MARKERS)


def asks_for_help(command: str) -> bool:
    return includes_any(command, NEED_HELP_MARKERS) or (
        includes_any(command, ("help me", "help with"))
        and includes_any(command, TECH_HELP_MARKERS)
    ) or (
        includes_any(command, TECH_HELP_MARKERS)
        and includes_any(command, ("not python", "other stuff", "learn", "difficult", "hard"))
    )


def asks_about_external_tools(command: str) -> bool:
    return includes_any(command, EXTERNAL_TOOL_MARKERS) or (
        includes_any(command, ("connect", "access", "setup", "set up"))
        and includes_any(command, MCP_CONNECTOR_MARKERS)
    )


def asks_about_email_work(command: str) -> bool:
    return includes_any(command, EMAIL_WORK_MARKERS) or (
        includes_any(command, SPREADSHEET_WORK_MARKERS)
        and includes_any(command, ("send", "draft", "read", "outlook", "email", "boss"))
    )


def respond_to_onboarding_choice(
    command: str,
    state: ConversationReflexState,
) -> AssistantResponse | None:
    if not state.onboarding_active:
        return None

    if asks_about_email_work(command) or command in {"email", "draft email"}:
        state.active_work_topic = "email"
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Email",
            speech=(
                "Good. Email lane. Give me recipient, raw facts, and normal tone. "
                "If sending needs Outlook, we connect it after docs and approval."
            ),
        )

    if includes_any(command, ("calendar", "meeting", "schedule", "invite")):
        state.active_work_topic = "calendar"
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Calendar",
            speech=(
                "Good. Calendar lane. Tell me who, when, and why. I can draft now; "
                "real invites need a connected calendar and approval."
            ),
        )

    if asks_for_news_updates(command):
        state.onboarding_active = False
        state.active_work_topic = "news"
        state.pending_routine = "news updates"
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="News updates",
            speech=news_update_response(command),
        )

    if includes_any(command, ("routine", "routines", "reminder", "weather", "news")):
        state.active_work_topic = "routine"
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Routine",
            speech=(
                "Good. Routine lane. Say what, when, and how often. Daily weather "
                "or news can stay global, no project needed."
            ),
        )

    if includes_any(command, ("project", "projects")):
        state.active_work_topic = "project"
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Project",
            speech=(
                "Good. Project lane. Give me the name and goal. I can hold notes, "
                "tasks, decisions, and connectors around it."
            ),
        )

    if includes_any(command, ("connect", "connector", "app", "apps", "tool", "tools")):
        state.active_work_topic = "connector"
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Connector",
            speech=(
                "Good. Connector lane. Name the app and what you want from it. "
                "I check docs, scopes, and risk before anything real."
            ),
        )

    if includes_any(command, ("file", "files", "document", "documents", "read", "summarize")):
        state.active_work_topic = "files"
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Files",
            speech=(
                "Good. File lane. Tell me what to read or summarize. Read-only "
                "first. No secret digging."
            ),
        )

    return None


def respond_to_pending_connector_setup(
    command: str,
    state: ConversationReflexState,
) -> AssistantResponse | None:
    if not state.pending_connector_setup:
        return None

    if includes_any(command, CONNECTOR_SETUP_MARKERS):
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Connector setup",
            speech=(
                "We get them by making a connector doc: service, docs URL, auth, "
                "scopes, read actions, write actions, approvals. Then implement "
                "read-only first."
            ),
        )

    if includes_any(command, MCP_CONNECTOR_MARKERS):
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="MCP",
            speech=(
                "MCP can be a connector path. Blob does not self-install it yet. "
                "We greenlight the service, write the connector doc, then wire one "
                "safe action."
            ),
        )

    return None


def respond_to_pending_routine(
    text: str,
    command: str,
    state: ConversationReflexState,
) -> AssistantResponse | None:
    if state.pending_routine is None:
        return None

    if asks_for_news_updates(command):
        state.active_work_topic = "news"
        state.pending_routine = "news updates"
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="News updates",
            speech=news_update_response(command),
        )

    if state.pending_routine == "news updates" and describes_news_trigger(command):
        state.pending_routine_draft_ready = True
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="News trigger",
            speech=(
                "Got it. Trigger shape: send updates when a source flags breaking "
                "news or a tracked topic crosses the urgency threshold. Still needs "
                "news connector, scheduler, and notifications."
            ),
        )

    if asks_about_missing_live_check(command):
        return AssistantResponse(
            face_state=FaceState.CONCERNED,
            caption="No live check",
            speech=(
                "Correct. I cannot check live weather or news yet. No connector "
                "result, no fake brief. I can draft the routine spec."
            ),
        )

    if asks_to_schedule_job(command):
        state.pending_routine_draft_ready = True
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Schedule draft",
            speech=(
                "Not created yet. I can draft the scheduled job: 08:00 daily, "
                "location, weather connector, news connector, worker, approval."
            ),
        )

    if is_affirmation(command) and state.pending_routine_draft_ready:
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Routine draft",
            speech=routine_draft_response(state),
        )

    if asks_about_fake_routine_creation(command):
        return AssistantResponse(
            face_state=FaceState.CONCERNED,
            caption="Correction",
            speech=(
                "Correct. I did not create a scheduled routine. Current state is "
                "only a draft. Real creation needs database storage and a worker."
            ),
        )

    if asks_for_continuation_after_routine_error(command):
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Next move",
            speech=(
                "Next move is concrete: add routine storage, add a scheduler "
                "worker, then connect weather/news read actions. Until then, draft only."
            ),
        )

    if state.pending_routine_location is None and looks_like_location(text, command):
        state.pending_routine_location = text.strip()
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Location",
            speech=(
                f"{text.strip()} noted for the routine draft. Still no live weather "
                "or news yet. Need connectors and scheduler before it can run."
            ),
        )

    return None


def asks_about_missing_live_check(command: str) -> bool:
    return includes_any(
        command,
        (
            "cant even check",
            "can't even check",
            "can not even check",
            "cannot even check",
            "you cant check",
            "you can't check",
            "you cannot check",
            "dont even check",
            "don't even check",
        ),
    )


def describes_news_trigger(command: str) -> bool:
    return includes_any(
        command,
        (
            "when they happen",
            "as they happen",
            "breaking",
            "live",
            "right away",
            "throughout the day",
        ),
    )


def asks_to_schedule_job(command: str) -> bool:
    return includes_any(
        command,
        (
            "scheduled job",
            "schedule job",
            "set up a scheduled",
            "setup a scheduled",
            "create a routine",
            "set up routine",
            "setup routine",
            "set it up",
            "schedule it",
        ),
    )


def asks_about_fake_routine_creation(command: str) -> bool:
    return ("database" in command and includes_any(command, ("routine", "scheduled", "job"))) or (
        includes_any(command, ("how did you create", "you created", "created a scheduled"))
    )


def asks_for_continuation_after_routine_error(command: str) -> bool:
    return includes_any(
        command,
        (
            "and?",
            "ok and",
            "then go quiet",
            "go quiet",
            "you cant just say",
            "you can't just say",
        ),
    )


def is_affirmation(command: str) -> bool:
    return command.strip(" .!?") in {"yes", "ye", "yeah", "yep", "ok", "okay", "sure"}


def looks_like_location(text: str, command: str) -> bool:
    compact = command.strip(" .!?")
    if not compact:
        return False

    if len(compact.split()) > 4:
        return False

    blocked = GREETING_COMMANDS | WELP_COMMANDS | LAUGHTER_COMMANDS
    if compact in blocked:
        return False

    return all(part.replace("-", "").isalpha() for part in text.strip().split())


def routine_draft_response(state: ConversationReflexState) -> str:
    location = state.pending_routine_location or "location missing"
    return (
        f"Draft only: Daily Brief, 08:00 daily, location {location}. "
        "Needs routine DB, scheduler worker, weather connector, news connector."
    )


def onboarding_response() -> str:
    return (
        "First pick one small job: draft email, schedule meeting, read file, "
        "set routine, or connect app. Say it messy. I will shape it."
    )


def where_to_start_response(state: ConversationReflexState) -> str:
    if state.active_work_topic == "email":
        return (
            "Start with three messy bits: who it is for, the raw stats, and the "
            "tone. I will shape the email."
        )

    return onboarding_response()


def capability_response() -> str:
    return (
        "I turn talk into work. Right now I can chat through the active model, "
        "store/search memory, create local notes, show connector status, "
        "connect/disconnect registered connectors, and run web_search if Brave "
        "is configured. Next real unlock: activity logs and approvals."
    )


def help_response(command: str) -> str:
    if "lost" in command:
        return (
            "Okay. Lost-project mode. We make one handle: goal, blocker, or next "
            "file. Send one messy sentence."
        )

    if includes_any(command, TECH_HELP_MARKERS):
        return (
            "Good. Code-help lane. Paste the error, file, or goal. I will help "
            "with the next small step, not a whole lecture."
        )

    return (
        "Okay. Small rescue mode. Pick the shape: code help, email, schedule, "
        "routine, or connect app."
    )


def news_update_response(command: str) -> str:
    if includes_any(command, ("live", "throughout the day", "when they happen", "breaking")):
        return (
            "That is live news alerts, not a project. Shape: choose topics and "
            "sources, set urgency threshold, quiet hours, and push notifications. "
            "I cannot run it until news + notification connectors exist."
        )

    return (
        "Good. News tracking should be a global routine. Pick topics, sources, "
        "urgency threshold, quiet hours, and where I notify you."
    )


def stuck_response(state: ConversationReflexState) -> str:
    if state.pending_routine == "news updates" or state.active_work_topic == "news":
        return (
            "A bit. The missing piece is not personality; it is capability. News "
            "needs a connector, scheduler, notification path, and activity log."
        )

    if state.pending_routine is not None:
        return (
            "A bit. I can draft the routine, but I cannot run it until storage, "
            "a scheduler worker, and the connector exist."
        )

    return (
        "A little. The terminal still has too many scripted guardrails and too few "
        "real actions. Best next move: build activity logs, approvals, then Calendar."
    )


def email_work_response(command: str) -> str:
    if includes_any(command, ("excel", "outlook", "sheet", "spreadsheet")):
        return (
            "Yes. That is Blob-shaped. Excel and Outlook are not connected yet. "
            "First read the sheet, draft in your voice, then ask before sending."
        )

    return (
        "Yep. Good Blob job. Give me raw facts, who it is for, and your normal "
        "tone. I will make it professional without office fog."
    )


def external_tools_response(command: str) -> str:
    if includes_any(command, MCP_CONNECTOR_MARKERS):
        return (
            "Good connector idea. GitHub can start read-only. Codex or MCP needs "
            "a connector doc too: docs, auth, scopes, actions, approvals."
        )

    if includes_any(command, ("outlook", "excel", "email", "sheet", "spreadsheet")):
        return (
            "Correct. Blob connects through server connectors. For Excel and "
            "Outlook we need docs, scopes, and approval. Read first, draft second, "
            "send only after you approve."
        )

    return (
        "Correct. Blob connects through server connectors, not magic hands. First "
        "we check docs, scopes, and risk. Then read, draft, approved write."
    )


def is_personality_feedback(command: str) -> bool:
    if "blob" in command and "personality" in command:
        return True

    complaint_words = (
        "boring",
        "bland",
        "wall",
        "llm",
        "bot",
        "unique",
        "fun",
        "quirky",
    )
    return any(word in command for word in complaint_words) and any(
        marker in command
        for marker in (
            "you",
            "blob",
            "behave",
            "personality",
            "feel",
            "should",
        )
    )


def personality_feedback_situation(command: str) -> str:
    if "wall" in command or "bland" in command:
        return "personality feedback: too bland"

    if "llm" in command:
        return "personality feedback: too LLM"

    if "fun" in command or "quirky" in command:
        return "personality feedback: needs more character"

    return "personality feedback"


def personality_feedback_options(command: str) -> tuple[str, ...]:
    if "wall" in command or "bland" in command:
        return (
            "Yeah. Wall mode. Bad texture. Smaller and stranger.",
            "Noted. Less wall. More tiny machine.",
            "Correct. Flat surface detected. Fixing texture.",
        )

    if "llm" in command:
        return (
            "Yeah. Less polished mush. More actual Blob.",
            "Agreed. Less chatbot foam. More working little machine.",
            "Yep. Remove smooth paste. Leave the edges on.",
        )

    if "fun" in command or "quirky" in command:
        return (
            "Okay. More little robot. Less office chair.",
            "Got it. Less furniture. More blinking machine.",
            "Noted. Funner, but not circus.",
        )

    return (
        "Noted. Less smooth. More Blob.",
        "Marked. The shape changes a little.",
        "Okay. I will be less polished object.",
    )


def directed_response(
    state: ConversationReflexState,
    face_state: FaceState,
    caption: str,
    situation: str,
    instruction: str,
    fallback_options: tuple[str, ...],
) -> ConversationDirective:
    return ConversationDirective(
        face_state=face_state,
        caption=caption,
        situation=situation,
        instruction=instruction,
        fallback_speech=state.next_directive_fallback(situation, fallback_options),
    )


def includes_any(value: str, needles: tuple[str, ...]) -> bool:
    return any(needle in value for needle in needles)
