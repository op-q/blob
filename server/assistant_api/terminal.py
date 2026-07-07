from __future__ import annotations

import os
import select
import shutil
import sys
import termios
import textwrap

from .session import AssistantResponse, AssistantSession, FaceState, parse_terminal_message
from .bootstrap import (
    build_auth_service_from_environment,
    build_runtime_from_environment,
    load_dotenv,
)
from .chat_logs import ChatSessionLogger
from .personality import DEFAULT_VOICE_PROFILE

DEFAULT_IDLE_NUDGE_SECONDS = 45
MAX_IDLE_NUDGES = 2


def main() -> None:
    load_dotenv()
    session = AssistantSession(
        auth_service=build_auth_service_from_environment(),
        runtime=build_runtime_from_environment(),
        voice_profile=DEFAULT_VOICE_PROFILE,
    )
    chat_logger = ChatSessionLogger.from_environment()
    idle_nudge_seconds = terminal_idle_nudge_seconds()
    idle_nudge_count = 0
    enter_terminal_screen()
    try:
        response = session.opening_response()
        chat_logger.log_response("assistant.opening", response)
        render_terminal(response)

        while True:
            timeout_seconds = (
                idle_nudge_seconds
                if can_send_idle_nudge(session, idle_nudge_count)
                else None
            )
            try:
                raw_input = read_terminal_line(timeout_seconds=timeout_seconds)
            except (EOFError, KeyboardInterrupt):
                response = done_response()
                chat_logger.log_response("assistant.done", response)
                render_terminal(response)
                return

            if raw_input is None:
                nudge = session.idle_nudge_response()
                if nudge is None:
                    continue
                idle_nudge_count += 1
                chat_logger.log_response("assistant.nudge", nudge)
                render_terminal(nudge)
                continue

            idle_nudge_count = 0
            chat_logger.log_user(raw_input)
            if raw_input.strip().lower() in {"quit", "exit"}:
                response = done_response()
                chat_logger.log_response("assistant.done", response)
                render_terminal(response)
                return

            response = session.respond(parse_terminal_message(raw_input))
            chat_logger.log_response("assistant.response", response)
            render_terminal(response)
    finally:
        leave_terminal_screen()


def done_response() -> AssistantResponse:
    return AssistantResponse(
        face_state=FaceState.DONE,
        caption="Done",
        speech="Bye.",
    )


def print_response(response: AssistantResponse) -> None:
    print(f"\n[{response.face_state.value}] {response.caption}")
    if response.current_project:
        print(f"project> {response.current_project}")
    print(f"assistant> {response.speech}")
    if response.content:
        print()
        print(response.content)


def can_send_idle_nudge(session: AssistantSession, idle_nudge_count: int) -> bool:
    return (
        session.awake
        and not session.knocked_out
        and session.runtime is not None
        and idle_nudge_count < MAX_IDLE_NUDGES
    )


def read_terminal_line(timeout_seconds: int | None) -> str | None:
    if not sys.stdin.isatty():
        return read_terminal_line_canonical(timeout_seconds)

    sys.stdout.write("\n")
    sys.stdout.write(input_prompt())
    sys.stdout.flush()

    old_settings = termios.tcgetattr(sys.stdin)
    new_settings = old_settings[:]
    new_settings[3] = new_settings[3] & ~(termios.ICANON | termios.ECHO)
    new_settings[6][termios.VMIN] = 0
    new_settings[6][termios.VTIME] = 0
    termios.tcsetattr(sys.stdin, termios.TCSADRAIN, new_settings)
    try:
        return read_terminal_line_raw(timeout_seconds)
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)


def read_terminal_line_canonical(timeout_seconds: int | None) -> str | None:
    sys.stdout.write("\n")
    sys.stdout.write(input_prompt())
    sys.stdout.flush()

    ready, _, _ = select.select([sys.stdin], [], [], timeout_seconds)
    if not ready:
        return None

    line = sys.stdin.readline()
    if line == "":
        raise EOFError
    return line.rstrip("\n")


def read_terminal_line_raw(timeout_seconds: int | None) -> str | None:
    line: list[str] = []
    while True:
        wait_seconds = None if line else timeout_seconds
        ready, _, _ = select.select([sys.stdin], [], [], wait_seconds)
        if not ready:
            return None

        char = sys.stdin.read(1)
        if char == "":
            raise EOFError
        if char == "\x03":
            raise KeyboardInterrupt
        if char == "\x04" and not line:
            raise EOFError
        if char in {"\r", "\n"}:
            sys.stdout.write("\n")
            sys.stdout.flush()
            return "".join(line)
        if char in {"\x7f", "\b"}:
            if line:
                line.pop()
                sys.stdout.write("\b \b")
                sys.stdout.flush()
            continue
        if char == "\x1b":
            discard_escape_sequence()
            continue
        if char >= " ":
            line.append(char)
            sys.stdout.write(char)
            sys.stdout.flush()


def discard_escape_sequence() -> None:
    while True:
        ready, _, _ = select.select([sys.stdin], [], [], 0.01)
        if not ready:
            return

        char = sys.stdin.read(1)
        if char == "" or char.isalpha() or char == "~":
            return


def render_terminal(response: AssistantResponse) -> None:
    clear_screen()
    width, height = terminal_size()
    face = pixel_face_for(response.face_state)
    speech_lines = wrap_centered(response.speech, width, max_width=72)
    content_lines = format_content(response.content, width)
    context_lines = terminal_context_lines(response, width)

    block = [
        *face,
        "",
        *speech_lines,
    ]
    if context_lines:
        block = [*context_lines, "", *block]
    if content_lines:
        block.extend(["", *content_lines])

    top_padding = max(1, (height - len(block) - 4) // 2)
    sys.stdout.write("\n" * top_padding)
    for line in block:
        sys.stdout.write(f"{line}\n")
    sys.stdout.flush()


def clear_screen() -> None:
    sys.stdout.write("\033[2J\033[3J\033[H")


def enter_terminal_screen() -> None:
    if sys.stdout.isatty():
        sys.stdout.write("\033[?1049h")
        sys.stdout.flush()


def leave_terminal_screen() -> None:
    if sys.stdout.isatty():
        sys.stdout.write("\033[?1049l")
        sys.stdout.flush()


def terminal_size() -> tuple[int, int]:
    size = shutil.get_terminal_size(fallback=(88, 28))
    return size.columns, size.lines


def input_prompt() -> str:
    width, _height = terminal_size()
    left = max(0, (width - 48) // 2)
    return (" " * left) + "> "


def center_text(text: str, width: int) -> str:
    return text.center(width)


def terminal_context_lines(response: AssistantResponse, width: int) -> list[str]:
    if not response.current_project:
        return []
    return [dim(center_text(f"inside project: {response.current_project}", width))]


def wrap_centered(text: str, width: int, *, max_width: int) -> list[str]:
    wrap_width = max(24, min(max_width, width - 8))
    lines: list[str] = []
    for paragraph in text.splitlines() or [""]:
        wrapped = textwrap.wrap(paragraph, width=wrap_width) or [""]
        lines.extend(center_text(line, width) for line in wrapped)
    return lines


def format_content(content: str | None, width: int) -> list[str]:
    if not content:
        return []

    box_width = max(36, min(76, width - 8))
    left = max(0, (width - box_width) // 2)
    prefix = " " * left
    border = prefix + ("-" * box_width)
    lines = [border]
    for raw_line in content.splitlines():
        if not raw_line.strip():
            lines.append(prefix + "")
            continue
        wrapped = textwrap.wrap(raw_line, width=box_width - 4) or [""]
        lines.extend(prefix + f"  {line}" for line in wrapped)
    lines.append(border)
    return lines


def pixel_face_for(face_state: FaceState) -> list[str]:
    eyes = pixel_eyes(face_state)
    mouth = pixel_mouth(face_state)
    art = [
        f"          {eyes}          ",
        f"            {mouth}            ",
    ]
    width, _height = terminal_size()
    return [center_text(line, width) for line in art]


def pixel_eyes(face_state: FaceState) -> str:
    if face_state == FaceState.SLEEPING:
        return "#       #"
    if face_state == FaceState.THINKING:
        return "#       #"
    if face_state == FaceState.HAPPY:
        return "#       #"
    if face_state == FaceState.CONCERNED:
        return "#       #"
    if face_state == FaceState.ERROR:
        return "#       #"
    if face_state == FaceState.LISTENING:
        return "#       #"
    return "#       #"


def pixel_mouth(face_state: FaceState) -> str:
    if face_state == FaceState.SLEEPING:
        return "###"
    if face_state == FaceState.HAPPY:
        return "#####"
    if face_state == FaceState.THINKING:
        return "###"
    if face_state == FaceState.ERROR:
        return "###"
    if face_state == FaceState.LISTENING:
        return "###"
    return "###"


def dim(text: str) -> str:
    return f"\033[2m{text}\033[0m"


def terminal_idle_nudge_seconds() -> int:
    raw = os.environ.get("ASSISTANT_TERMINAL_IDLE_NUDGE_SECONDS", "").strip()
    if not raw:
        return DEFAULT_IDLE_NUDGE_SECONDS
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_IDLE_NUDGE_SECONDS
    return max(10, value)
