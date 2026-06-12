import unittest

from server.ui import ActionStyle, IconName, connector_prompt


class UIPrimitiveTests(unittest.TestCase):
    def test_connector_prompt_uses_minimal_pill_buttons(self) -> None:
        block = connector_prompt("github")

        self.assertEqual(block.type, "connector_prompt")
        self.assertEqual(block.icon, IconName.GITHUB)
        self.assertEqual(block.buttons[0].label, "Connect")
        self.assertEqual(block.buttons[0].style, ActionStyle.SUCCESS)
        self.assertEqual(block.buttons[1].label, "Cancel")
        self.assertEqual(block.buttons[1].style, ActionStyle.NEUTRAL)

    def test_connector_prompt_serializes_for_thin_clients(self) -> None:
        payload = connector_prompt("github").as_dict()

        self.assertEqual(payload["icon"], "github")
        self.assertEqual(
            payload["buttons"],
            [
                {"label": "Connect", "action": "connect.github", "style": "success"},
                {"label": "Cancel", "action": "cancel", "style": "neutral"},
            ],
        )


if __name__ == "__main__":
    unittest.main()

