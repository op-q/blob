from __future__ import annotations

from dataclasses import dataclass
import html
import ipaddress
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from .services import (
    ActionParameter,
    ServiceAction,
    ServiceRequest,
    ServiceResult,
    ServiceResultStatus,
)


MAX_FEED_BYTES = 1_000_000
MAX_REDIRECTS = 3
RSS_ACTIONS = (
    ServiceAction(
        name="read_feed",
        description="Read recent items from one public RSS or Atom feed.",
        parameters=(
            ActionParameter(
                name="url",
                type="string",
                required=True,
                description="Public HTTP(S) RSS or Atom feed URL.",
            ),
            ActionParameter(
                name="limit",
                type="integer",
                required=False,
                description="Maximum items to return, from 1 to 20.",
            ),
        ),
    ),
)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


@dataclass(frozen=True)
class RssItem:
    title: str
    url: str
    summary: str
    source: str
    published_at: str = ""

    def as_dict(self) -> dict[str, str]:
        data = {
            "title": self.title,
            "url": self.url,
            "summary": self.summary,
            "source": self.source,
            "published_at": self.published_at,
        }
        return {key: value for key, value in data.items() if value}


class RssConnector:
    name = "rss"
    actions = RSS_ACTIONS

    def __init__(
        self,
        *,
        timeout_seconds: float = 10.0,
        opener=None,
        resolver=socket.getaddrinfo,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.opener = opener
        self.resolver = resolver
        self._safe_opener = urllib.request.build_opener(_NoRedirectHandler())

    def run(self, request: ServiceRequest) -> ServiceResult:
        if request.action_name != "read_feed":
            return ServiceResult(
                summary=f"rss.{request.action_name} is not supported.",
                status=ServiceResultStatus.UNSUPPORTED_ACTION,
            )
        url = clean_text(request.parameters.get("url"))
        if not url:
            return ServiceResult(
                summary="rss.read_feed needs a public feed URL.",
                status=ServiceResultStatus.MISSING_INPUT,
            )
        try:
            validate_public_feed_url(url, resolver=self.resolver)
        except ValueError as exc:
            return ServiceResult(
                summary=f"RSS feed URL refused: {exc}",
                data={"error": "invalid_url"},
                status=ServiceResultStatus.MISSING_INPUT,
            )

        limit = safe_limit(request.parameters.get("limit"))
        try:
            payload, final_url = self._fetch(url)
            feed_title, items = parse_feed(payload, feed_url=final_url, limit=limit)
        except Exception as exc:
            return ServiceResult(
                summary=f"RSS feed read failed: {str(exc) or exc.__class__.__name__}",
                data={"error": "feed_read_failed"},
                status=ServiceResultStatus.FAILED,
            )
        return ServiceResult(
            summary=(
                f"RSS returned {len(items)} item(s) from {feed_title}."
                if items
                else f"RSS returned no items from {feed_title}."
            ),
            data={
                "feed_title": feed_title,
                "feed_url": final_url,
                "items": [item.as_dict() for item in items],
            },
            status=(
                ServiceResultStatus.SUCCESS
                if items
                else ServiceResultStatus.NO_RESULTS
            ),
        )

    def _fetch(self, url: str) -> tuple[bytes, str]:
        current_url = url
        for redirect_count in range(MAX_REDIRECTS + 1):
            validate_public_feed_url(current_url, resolver=self.resolver)
            request = urllib.request.Request(
                current_url,
                headers={
                    "Accept": "application/atom+xml, application/rss+xml, application/xml, text/xml",
                    "User-Agent": "blob-assistant",
                },
            )
            try:
                response = self._open(request)
            except urllib.error.HTTPError as exc:
                if exc.code not in {301, 302, 303, 307, 308}:
                    raise RuntimeError(f"HTTP {exc.code}") from exc
                location = exc.headers.get("Location", "")
                if not location:
                    raise RuntimeError("redirect response had no Location") from exc
                if redirect_count >= MAX_REDIRECTS:
                    raise RuntimeError("too many redirects") from exc
                current_url = urllib.parse.urljoin(current_url, location)
                continue

            with response:
                final_url = response.geturl() if hasattr(response, "geturl") else current_url
                validate_public_feed_url(final_url, resolver=self.resolver)
                body = response.read(MAX_FEED_BYTES + 1)
            if len(body) > MAX_FEED_BYTES:
                raise RuntimeError("feed response exceeded 1000000 bytes")
            return body, final_url
        raise RuntimeError("too many redirects")

    def _open(self, request: urllib.request.Request):  # type: ignore[no-untyped-def]
        if self.opener is not None:
            return self.opener(request, timeout=self.timeout_seconds)
        return self._safe_opener.open(request, timeout=self.timeout_seconds)


def validate_public_feed_url(url: str, *, resolver=socket.getaddrinfo) -> None:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("use a full HTTP(S) URL")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("credentials are not allowed in feed URLs")
    hostname = parsed.hostname.rstrip(".").lower()
    if hostname == "localhost" or hostname.endswith((".localhost", ".local")):
        raise ValueError("local feed hosts are not allowed")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        addresses = resolver(hostname, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"feed host could not be resolved: {exc}") from exc
    if not addresses:
        raise ValueError("feed host did not resolve")
    for address in addresses:
        raw_ip = address[4][0]
        try:
            resolved = ipaddress.ip_address(raw_ip)
        except ValueError as exc:
            raise ValueError("feed host resolved to an invalid address") from exc
        if not resolved.is_global:
            raise ValueError("private or reserved feed addresses are not allowed")


def parse_feed(payload: bytes, *, feed_url: str, limit: int) -> tuple[str, list[RssItem]]:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise ValueError("feed returned malformed XML") from exc
    root_name = local_name(root.tag)
    if root_name in {"rss", "rdf"}:
        return parse_rss(root, feed_url=feed_url, limit=limit)
    if root_name == "feed":
        return parse_atom(root, feed_url=feed_url, limit=limit)
    raise ValueError(f"unsupported feed root {root_name!r}")


def parse_rss(root: ET.Element, *, feed_url: str, limit: int) -> tuple[str, list[RssItem]]:
    channel = first_child(root, "channel")
    if channel is None:
        channel = root
    title = child_text(channel, "title") or host_label(feed_url)
    item_parent = root if local_name(root.tag) == "rdf" else channel
    raw_items = descendants(item_parent, "item")
    items = [
        RssItem(
            title=child_text(item, "title") or "Untitled",
            url=child_text(item, "link"),
            summary=plain_text(
                child_text(item, "description") or child_text(item, "encoded")
            ),
            source=title,
            published_at=child_text(item, "pubDate") or child_text(item, "date"),
        )
        for item in raw_items[:limit]
    ]
    return title, items


def parse_atom(root: ET.Element, *, feed_url: str, limit: int) -> tuple[str, list[RssItem]]:
    title = child_text(root, "title") or host_label(feed_url)
    items: list[RssItem] = []
    for entry in descendants(root, "entry")[:limit]:
        items.append(
            RssItem(
                title=child_text(entry, "title") or "Untitled",
                url=atom_link(entry),
                summary=plain_text(
                    child_text(entry, "summary") or child_text(entry, "content")
                ),
                source=title,
                published_at=child_text(entry, "published") or child_text(entry, "updated"),
            )
        )
    return title, items


def first_child(element: ET.Element, name: str) -> ET.Element | None:
    return next((child for child in element if local_name(child.tag) == name), None)


def descendants(element: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in element.iter() if local_name(child.tag) == name]


def child_text(element: ET.Element, name: str) -> str:
    child = first_child(element, name)
    return clean_text("".join(child.itertext())) if child is not None else ""


def atom_link(entry: ET.Element) -> str:
    links = [child for child in entry if local_name(child.tag) == "link"]
    for link in links:
        if link.attrib.get("rel", "alternate") == "alternate" and link.attrib.get("href"):
            return clean_text(link.attrib["href"])
    return clean_text(links[0].attrib.get("href")) if links else ""


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def plain_text(value: str) -> str:
    without_tags = re.sub(r"<[^>]+>", " ", value)
    return clean_text(html.unescape(without_tags))[:2000]


def host_label(url: str) -> str:
    return urllib.parse.urlsplit(url).hostname or "RSS"


def safe_limit(value: object) -> int:
    try:
        parsed = int(value or 10)
    except (TypeError, ValueError):
        parsed = 10
    return max(1, min(parsed, 20))


def clean_text(value: object) -> str:
    return " ".join(str(value or "").strip().split())
