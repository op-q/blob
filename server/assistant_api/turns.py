from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re


CANDIDATE_MS = 250
DUCK_MS = 500
YIELD_MS = 850


class TurnAction(StrEnum):
    ACCEPT = "accept"
    BACKCHANNEL = "backchannel"
    CANDIDATE = "candidate"
    DUCK = "duck"
    YIELD = "yield"


@dataclass(frozen=True)
class TurnDecision:
    action: TurnAction
    reason: str
    route_to_runtime: bool = False
    cancel_assistant_speech: bool = False
    duck_assistant_speech: bool = False


@dataclass
class TurnManager:
    assistant_speaking: bool = False
    assistant_ducked: bool = False

    def mark_assistant_speaking(self) -> None:
        self.assistant_speaking = True
        self.assistant_ducked = False

    def mark_assistant_finished(self) -> None:
        self.assistant_speaking = False
        self.assistant_ducked = False

    def decide_transcript(
        self,
        text: str,
        *,
        duration_ms: int = 0,
        is_final: bool = False,
    ) -> TurnDecision:
        normalized = normalize_turn_text(text)
        if not normalized:
            return TurnDecision(TurnAction.CANDIDATE, reason="empty_transcript")

        if not self.assistant_speaking:
            return TurnDecision(
                TurnAction.ACCEPT,
                reason="user_has_floor",
                route_to_runtime=is_final,
            )

        if is_backchannel(normalized):
            return TurnDecision(TurnAction.BACKCHANNEL, reason="backchannel")

        if has_interrupt_signal(normalized):
            should_route = is_final and not is_interrupt_only(normalized)
            self.mark_assistant_finished()
            return TurnDecision(
                TurnAction.YIELD,
                reason="interrupt_phrase",
                route_to_runtime=should_route,
                cancel_assistant_speech=True,
            )

        if duration_ms >= YIELD_MS:
            self.mark_assistant_finished()
            return TurnDecision(
                TurnAction.YIELD,
                reason="sustained_overlap",
                route_to_runtime=is_final,
                cancel_assistant_speech=True,
            )

        if is_final:
            self.mark_assistant_finished()
            return TurnDecision(
                TurnAction.YIELD,
                reason="final_user_turn",
                route_to_runtime=True,
                cancel_assistant_speech=True,
            )

        if duration_ms >= DUCK_MS:
            self.assistant_ducked = True
            return TurnDecision(
                TurnAction.DUCK,
                reason="possible_interruption",
                duck_assistant_speech=True,
            )

        return TurnDecision(TurnAction.CANDIDATE, reason="short_overlap")


BACKCHANNELS = {
    "ah",
    "haha",
    "hm",
    "hmm",
    "lol",
    "mhm",
    "mm",
    "mmhm",
    "ok",
    "okay",
    "right",
    "sure",
    "uh huh",
    "uh-huh",
    "yeah",
    "yeah exactly",
    "yep",
}

INTERRUPT_PHRASES = {
    "actually",
    "blob stop",
    "can i",
    "hang on",
    "hold on",
    "let me",
    "no",
    "pause",
    "stop",
    "wait",
}

INTERRUPT_ONLY = {
    "actually",
    "blob stop",
    "hang on",
    "hold on",
    "no",
    "pause",
    "stop",
    "wait",
}


def normalize_turn_text(text: str) -> str:
    lowered = text.lower().strip()
    lowered = re.sub(r"[^a-z0-9'\-\s]", "", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def is_backchannel(normalized_text: str) -> bool:
    if normalized_text in BACKCHANNELS:
        return True

    words = normalized_text.split()
    if len(words) > 3:
        return False

    return all(
        word in {"yeah", "yep", "right", "ok", "okay", "mhm", "mm"}
        for word in words
    )


def has_interrupt_signal(normalized_text: str) -> bool:
    return any(
        normalized_text == phrase or normalized_text.startswith(f"{phrase} ")
        for phrase in INTERRUPT_PHRASES
    )


def is_interrupt_only(normalized_text: str) -> bool:
    return normalized_text in INTERRUPT_ONLY
