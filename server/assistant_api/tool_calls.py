from __future__ import annotations

from dataclasses import dataclass
import json
import re


_TOOL_BLOCK_START = re.compile(r"^[ \t]*```[ \t]*blob-tool[ \t]*$", re.MULTILINE)
_TOOL_BLOCK_END = re.compile(r"^[ \t]*```[ \t]*$", re.MULTILINE)
_TRAILING_JSON_COMMA = re.compile(r",\s*([}\]])")
_TOOL_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")


@dataclass(frozen=True)
class ToolCall:
    connector: str
    action: str
    parameters: dict[str, object]


@dataclass(frozen=True)
class _ToolBlock:
    start: int
    end: int
    body: str


def parse_tool_call(model_text: str) -> tuple[str, ToolCall | None]:
    """Extract one fresh model-proposed tool call and keep it out of speech.

    Blocks that are malformed, incomplete, quoted, or duplicated never become
    executable calls. Recognized blob-tool fences are always removed from the
    returned speech so machine JSON cannot leak into voice output.
    """
    blocks = _tool_blocks(model_text)
    if not blocks:
        return model_text, None

    calls = [call for block in blocks if (call := _parse_block(block.body))]
    speech = _speech_without_blocks(model_text, blocks)
    if len(calls) != 1:
        return speech, None
    return speech, calls[0]


def tool_call_proposal_count(model_text: str) -> int:
    return sum(
        1
        for block in _tool_blocks(model_text)
        if _parse_block(block.body) is not None
    )


def _tool_blocks(model_text: str) -> list[_ToolBlock]:
    blocks: list[_ToolBlock] = []
    search_from = 0
    while start_match := _TOOL_BLOCK_START.search(model_text, search_from):
        body_start = start_match.end()
        if body_start < len(model_text) and model_text[body_start] == "\r":
            body_start += 1
        if body_start < len(model_text) and model_text[body_start] == "\n":
            body_start += 1

        end_match = _TOOL_BLOCK_END.search(model_text, body_start)
        if end_match is None:
            blocks.append(
                _ToolBlock(
                    start=start_match.start(),
                    end=len(model_text),
                    body=model_text[body_start:],
                )
            )
            break

        blocks.append(
            _ToolBlock(
                start=start_match.start(),
                end=end_match.end(),
                body=model_text[body_start:end_match.start()],
            )
        )
        search_from = end_match.end()
    return blocks


def _parse_block(body: str) -> ToolCall | None:
    candidate = body.strip()
    object_start = candidate.find("{")
    object_end = candidate.rfind("}")
    if object_start == -1 or object_end < object_start:
        return None
    candidate = candidate[object_start : object_end + 1]

    try:
        payload = json.loads(candidate)
    except json.JSONDecodeError:
        try:
            payload = json.loads(_TRAILING_JSON_COMMA.sub(r"\1", candidate))
        except json.JSONDecodeError:
            return None
    if not isinstance(payload, dict):
        return None

    connector = payload.get("connector")
    action = payload.get("action")
    parameters = payload.get("parameters", {})
    if not isinstance(connector, str) or not _TOOL_NAME.fullmatch(connector.strip()):
        return None
    if not isinstance(action, str) or not _TOOL_NAME.fullmatch(action.strip()):
        return None
    if not isinstance(parameters, dict) or not all(
        isinstance(name, str) for name in parameters
    ):
        return None

    return ToolCall(
        connector=connector.strip(),
        action=action.strip(),
        parameters=dict(parameters),
    )


def _speech_without_blocks(model_text: str, blocks: list[_ToolBlock]) -> str:
    parts: list[str] = []
    cursor = 0
    for block in blocks:
        parts.append(model_text[cursor:block.start])
        cursor = block.end
    parts.append(model_text[cursor:])
    speech = "".join(parts)
    speech = re.sub(r"[ \t]+\n", "\n", speech)
    speech = re.sub(r"\n{3,}", "\n\n", speech)
    return speech.strip()
