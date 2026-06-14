import json
import urllib.parse
import unittest

from server.connectors.services import ServiceRequest
from server.connectors.web_search import (
    BraveSearchConnector,
    parse_brave_web_results,
)


class WebSearchConnectorTests(unittest.TestCase):
    def test_missing_api_key_returns_unconfigured_result(self) -> None:
        connector = BraveSearchConnector(api_key="", opener=ExplodingOpener())

        result = connector.run(
            ServiceRequest(
                service_name="web_search",
                action_name="search_pages",
                parameters={"query": "Blob docs"},
            )
        )

        self.assertEqual(
            result.summary,
            "web_search is not configured. Set BRAVE_SEARCH_API_KEY.",
        )
        self.assertEqual(result.data["configured"], False)
        self.assertEqual(result.data["results"], [])

    def test_search_pages_builds_brave_request_and_parses_results(self) -> None:
        opener = CapturingOpener(
            {
                "web": {
                    "results": [
                        {
                            "title": "<b>Blob</b> docs",
                            "url": "https://example.com/blob",
                            "description": "Tiny &amp; useful.",
                            "profile": {"name": "Example"},
                            "page_age": "2026-06-14",
                        }
                    ]
                }
            }
        )
        connector = BraveSearchConnector(api_key="test-key", opener=opener)

        result = connector.run(
            ServiceRequest(
                service_name="web_search",
                action_name="search_pages",
                parameters={"query": "  Blob   docs  ", "count": 2},
            )
        )

        self.assertEqual(result.data["provider"], "brave")
        self.assertEqual(result.data["query"], "Blob docs")
        self.assertEqual(
            result.data["results"],
            [
                {
                    "title": "Blob docs",
                    "url": "https://example.com/blob",
                    "snippet": "Tiny & useful.",
                    "source": "Example",
                    "published_at": "2026-06-14",
                }
            ],
        )

        self.assertIsNotNone(opener.request)
        parsed_url = urllib.parse.urlparse(opener.request.full_url)
        query = urllib.parse.parse_qs(parsed_url.query)
        self.assertEqual(query["q"], ["Blob docs"])
        self.assertEqual(query["count"], ["2"])
        self.assertEqual(query["result_filter"], ["web"])
        self.assertEqual(query["text_decorations"], ["false"])
        self.assertEqual(opener.request.get_header("X-subscription-token"), "test-key")
        self.assertEqual(opener.timeout, 10.0)

    def test_parse_results_uses_url_host_when_profile_is_missing(self) -> None:
        results = parse_brave_web_results(
            {
                "web": {
                    "results": [
                        {
                            "title": "Example",
                            "url": "https://www.example.com/path",
                            "description": "hello",
                        }
                    ]
                }
            }
        )

        self.assertEqual(results[0].source, "example.com")


class FakeHTTPResponse:
    def __init__(self, payload: dict[str, object], status: int = 200) -> None:
        self.payload = payload
        self.status = status

    def __enter__(self):  # type: ignore[no-untyped-def]
        return self

    def __exit__(self, *args):  # type: ignore[no-untyped-def]
        return None

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")


class CapturingOpener:
    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = payload
        self.request = None
        self.timeout = None

    def __call__(self, request, timeout):  # type: ignore[no-untyped-def]
        self.request = request
        self.timeout = timeout
        return FakeHTTPResponse(self.payload)


class ExplodingOpener:
    def __call__(self, request, timeout):  # type: ignore[no-untyped-def]
        raise AssertionError("opener should not be called without an API key")


if __name__ == "__main__":
    unittest.main()
