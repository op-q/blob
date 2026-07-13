from __future__ import annotations

import socket
import unittest

from server.connectors.execution import ConnectorExecutionStatus, ConnectorExecutor
from server.connectors.rss import RssConnector
from server.connectors.services import ServiceRegistry, ServiceRequest, ServiceResultStatus


PUBLIC_ADDRESS = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
PRIVATE_ADDRESS = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))]


class FakeResponse:
    def __init__(self, body: bytes, url: str = "https://example.com/feed.xml") -> None:
        self.body = body
        self.url = url

    def __enter__(self):  # type: ignore[no-untyped-def]
        return self

    def __exit__(self, *args):  # type: ignore[no-untyped-def]
        return None

    def read(self, _limit: int) -> bytes:
        return self.body

    def geturl(self) -> str:
        return self.url


class FakeOpener:
    def __init__(self, body: bytes) -> None:
        self.body = body
        self.requests = []

    def __call__(self, request, timeout):  # type: ignore[no-untyped-def]
        self.requests.append((request, timeout))
        return FakeResponse(self.body, request.full_url)


def public_resolver(*_args, **_kwargs):  # type: ignore[no-untyped-def]
    return PUBLIC_ADDRESS


class RssConnectorTests(unittest.TestCase):
    def test_reads_rss_and_strips_markup(self) -> None:
        opener = FakeOpener(
            b"""<?xml version="1.0"?>
            <rss version="2.0"><channel><title>Example News</title>
              <item><title>First</title><link>https://example.com/first</link>
                <description><![CDATA[<b>Tiny</b> &amp; useful.]]></description>
                <pubDate>Mon, 13 Jul 2026 08:00:00 GMT</pubDate></item>
            </channel></rss>"""
        )
        connector = RssConnector(opener=opener, resolver=public_resolver)

        result = connector.run(
            ServiceRequest(
                service_name="rss",
                action_name="read_feed",
                parameters={"url": "https://example.com/feed.xml", "limit": 5},
            )
        )

        self.assertEqual(result.status, ServiceResultStatus.SUCCESS)
        self.assertEqual(result.data["feed_title"], "Example News")
        self.assertEqual(result.data["items"][0]["summary"], "Tiny & useful.")
        self.assertEqual(len(opener.requests), 1)

    def test_reads_atom_entry(self) -> None:
        opener = FakeOpener(
            b"""<feed xmlns="http://www.w3.org/2005/Atom">
              <title>Atom Wire</title><entry><title>Update</title>
              <link rel="alternate" href="https://example.com/update" />
              <summary>Short version.</summary><updated>2026-07-13T08:00:00Z</updated>
              </entry></feed>"""
        )
        result = RssConnector(opener=opener, resolver=public_resolver).run(
            ServiceRequest(
                service_name="rss",
                action_name="read_feed",
                parameters={"url": "https://example.com/atom"},
            )
        )

        self.assertEqual(result.data["items"][0]["title"], "Update")
        self.assertEqual(result.data["items"][0]["url"], "https://example.com/update")

    def test_refuses_private_address_before_fetch(self) -> None:
        opener = FakeOpener(b"never")

        result = RssConnector(
            opener=opener,
            resolver=lambda *_args, **_kwargs: PRIVATE_ADDRESS,
        ).run(
            ServiceRequest(
                service_name="rss",
                action_name="read_feed",
                parameters={"url": "http://127.0.0.1/feed"},
            )
        )

        self.assertEqual(result.status, ServiceResultStatus.MISSING_INPUT)
        self.assertIn("private or reserved", result.summary)
        self.assertEqual(opener.requests, [])

    def test_malformed_xml_is_structured_failure(self) -> None:
        result = RssConnector(
            opener=FakeOpener(b"<rss><broken>"),
            resolver=public_resolver,
        ).run(
            ServiceRequest(
                service_name="rss",
                action_name="read_feed",
                parameters={"url": "https://example.com/feed.xml"},
            )
        )

        self.assertEqual(result.status, ServiceResultStatus.FAILED)
        self.assertIn("malformed XML", result.summary)

    def test_executor_requires_connection_even_though_rss_is_keyless(self) -> None:
        opener = FakeOpener(
            b"<rss version='2.0'><channel><title>Wire</title></channel></rss>"
        )
        connector = RssConnector(
            opener=opener,
            resolver=public_resolver,
        )
        registry = ServiceRegistry(connectors={"rss": connector})
        request = ServiceRequest(
            service_name="rss",
            action_name="read_feed",
            parameters={"url": "https://example.com/feed.xml"},
        )

        blocked = ConnectorExecutor(registry).execute(request)

        self.assertEqual(
            blocked.decision.status,
            ConnectorExecutionStatus.CONNECTION_REQUIRED,
        )
        self.assertIsNone(blocked.result)

        allowed = ConnectorExecutor(
            registry,
            connected_services={"rss"},
        ).execute(request)

        self.assertEqual(allowed.decision.status, ConnectorExecutionStatus.ALLOWED)
        self.assertEqual(allowed.result.status, ServiceResultStatus.NO_RESULTS)
        self.assertEqual(len(opener.requests), 1)


if __name__ == "__main__":
    unittest.main()
