import unittest

from server.ui import (
    ActionStyle,
    ChoiceItem,
    ChoiceListBlock,
    FeedBlock,
    IconName,
    MeterBlock,
    NewsCard,
    StatBlock,
    connector_prompt,
)


class UIPrimitiveTests(unittest.TestCase):
    def test_connector_prompt_uses_minimal_pill_buttons(self) -> None:
        block = connector_prompt("github")

        self.assertEqual(block.type, "connector_prompt")
        self.assertEqual(block.icon, IconName.GITHUB)
        self.assertEqual(block.buttons[0].label, "Connect")
        self.assertEqual(block.buttons[0].style, ActionStyle.SUCCESS)
        self.assertEqual(len(block.buttons), 1)

    def test_connector_prompt_serializes_for_thin_clients(self) -> None:
        payload = connector_prompt("github").as_dict()

        self.assertEqual(payload["icon"], "github")
        self.assertEqual(
            payload["buttons"],
            [
                {"label": "Connect", "action": "connect.github", "style": "success"},
            ],
        )


class ContentBlockTests(unittest.TestCase):
    def test_news_card_serializes_with_stable_type(self) -> None:
        card = NewsCard(
            title="Local model beats benchmark",
            source="example.com",
            summary="One line summary.",
            expanded_body="The full Blob-written recap goes here.",
            url="https://example.com/a",
            thumbnail="https://example.com/a.png",
            published_at="2026-07-09T08:00:00Z",
        )

        self.assertEqual(
            card.as_dict(),
            {
                "type": "news_card",
                "title": "Local model beats benchmark",
                "source": "example.com",
                "summary": "One line summary.",
                "expanded_body": "The full Blob-written recap goes here.",
                "url": "https://example.com/a",
                "thumbnail": "https://example.com/a.png",
                "published_at": "2026-07-09T08:00:00Z",
            },
        )

    def test_news_card_optional_fields_default_to_none(self) -> None:
        payload = NewsCard(
            title="Headline",
            source="src",
            summary="sum",
            expanded_body="body",
        ).as_dict()

        self.assertIsNone(payload["url"])
        self.assertIsNone(payload["thumbnail"])
        self.assertIsNone(payload["published_at"])

    def test_meter_block_serializes(self) -> None:
        payload = MeterBlock(label="Codex usage", value=42, max=100, unit="requests").as_dict()

        self.assertEqual(
            payload,
            {
                "type": "meter",
                "label": "Codex usage",
                "value": 42,
                "max": 100,
                "unit": "requests",
            },
        )

    def test_stat_block_serializes(self) -> None:
        payload = StatBlock(label="Open PRs", value="3", trend="+1 today").as_dict()

        self.assertEqual(
            payload,
            {
                "type": "stat",
                "label": "Open PRs",
                "value": "3",
                "trend": "+1 today",
            },
        )

    def test_feed_block_serializes_children_recursively(self) -> None:
        feed = FeedBlock(
            title="Morning briefing",
            children=(
                StatBlock(label="Weather", value="18C"),
                MeterBlock(label="Codex usage", value=1, max=10),
            ),
        )

        payload = feed.as_dict()

        self.assertEqual(payload["type"], "feed")
        self.assertEqual(payload["title"], "Morning briefing")
        self.assertEqual(
            payload["children"],
            [
                {"type": "stat", "label": "Weather", "value": "18C", "trend": None},
                {"type": "meter", "label": "Codex usage", "value": 1, "max": 10, "unit": None},
            ],
        )

    def test_choice_list_block_serializes_numbered_items(self) -> None:
        block = ChoiceListBlock(
            title="Connectors",
            items=(
                ChoiceItem(id="1", label="Codex", detail="not connected", status="not_connected"),
                ChoiceItem(id="2", label="weather"),
            ),
        )

        payload = block.as_dict()

        self.assertEqual(payload["type"], "choice_list")
        self.assertEqual(payload["title"], "Connectors")
        self.assertEqual(
            payload["items"],
            [
                {
                    "id": "1",
                    "label": "Codex",
                    "detail": "not connected",
                    "status": "not_connected",
                },
                {"id": "2", "label": "weather", "detail": None, "status": None},
            ],
        )


if __name__ == "__main__":
    unittest.main()
