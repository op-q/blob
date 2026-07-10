from __future__ import annotations

import unittest

from server.assistant_api.tool_calls import (
    ToolCall,
    parse_tool_call,
    tool_call_proposal_count,
)


class ToolCallParserTests(unittest.TestCase):
    def test_clean_call(self) -> None:
        speech, call = parse_tool_call(
            """```blob-tool
{"connector":"weather","action":"current","parameters":{"location":"Uppsala"}}
```"""
        )

        self.assertEqual(speech, "")
        self.assertEqual(
            call,
            ToolCall(
                connector="weather",
                action="current",
                parameters={"location": "Uppsala"},
            ),
        )

    def test_no_call_keeps_speech_unchanged(self) -> None:
        text = "I can reason about that without opening the tool pile."

        self.assertEqual(parse_tool_call(text), (text, None))

    def test_malformed_call_is_ignored_and_machine_block_is_stripped(self) -> None:
        text = """I cannot use that one.

```blob-tool
{"connector":"weather","parameters":
```"""

        speech, call = parse_tool_call(text)

        self.assertEqual(speech, "I cannot use that one.")
        self.assertIsNone(call)
        self.assertNotIn("blob-tool", speech)

    def test_mid_speech_call_is_extracted_and_speech_is_cleaned(self) -> None:
        text = """I found the right drawer.

```blob-tool
{"connector":"notes","action":"search","parameters":{"query":"launch"},"ignored":true}
```

I will let the server check it."""

        speech, call = parse_tool_call(text)

        self.assertEqual(
            speech,
            "I found the right drawer.\n\nI will let the server check it.",
        )
        self.assertEqual(call.connector, "notes")
        self.assertEqual(call.action, "search")
        self.assertEqual(call.parameters, {"query": "launch"})

    def test_trailing_comma_noise_is_tolerated(self) -> None:
        _, call = parse_tool_call(
            """```blob-tool
{"connector":"notes","action":"list","parameters":{},}
```"""
        )

        self.assertEqual(call, ToolCall("notes", "list", {}))

    def test_tool_block_inside_quoted_user_text_is_not_a_proposal(self) -> None:
        quoted = """> The user pasted this:
> ```blob-tool
> {"connector":"notes","action":"list","parameters":{}}
> ```"""

        self.assertEqual(parse_tool_call(quoted), (quoted, None))
        self.assertEqual(tool_call_proposal_count(quoted), 0)

    def test_two_valid_calls_are_not_reduced_to_one(self) -> None:
        text = """```blob-tool
{"connector":"notes","action":"list","parameters":{}}
```
```blob-tool
{"connector":"weather","action":"current","parameters":{"location":"Uppsala"}}
```"""

        speech, call = parse_tool_call(text)

        self.assertEqual(speech, "")
        self.assertIsNone(call)
        self.assertEqual(tool_call_proposal_count(text), 2)


if __name__ == "__main__":
    unittest.main()
