from __future__ import annotations

import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from .services import (
    ActionParameter,
    ServiceAction,
    ServiceRequest,
    ServiceResult,
    ServiceResultStatus,
)


BRAVE_WEB_SEARCH_URL = "https://api.search.brave.com/res/v1/web/search"
DEFAULT_SEARCH_COUNT = 3
MAX_SEARCH_COUNT = 5
TAG_RE = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class WebSearchResult:
    title: str
    url: str
    snippet: str = ""
    source: str = ""
    published_at: str = ""

    def as_dict(self) -> dict[str, str]:
        data = {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "source": self.source,
            "published_at": self.published_at,
        }
        return {key: value for key, value in data.items() if value}


class BraveSearchConnector:
    name = "web_search"
    actions = (
        ServiceAction(
            name="search_pages",
            description="Search public web pages with Brave Search.",
            parameters=(
                ActionParameter("query", "string", True, "Public web search query."),
                ActionParameter(
                    "count",
                    "integer",
                    False,
                    "Number of results from 1 to 5.",
                ),
                ActionParameter(
                    "freshness",
                    "string",
                    False,
                    "Optional Brave freshness filter.",
                ),
            ),
        ),
    )

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = BRAVE_WEB_SEARCH_URL,
        timeout_seconds: float = 10.0,
        opener=urllib.request.urlopen,
    ) -> None:
        self.api_key = (
            api_key if api_key is not None else os.environ.get("BRAVE_SEARCH_API_KEY", "")
        ).strip()
        self.base_url = base_url
        self.timeout_seconds = timeout_seconds
        self.opener = opener

    def run(self, request: ServiceRequest) -> ServiceResult:
        if request.action_name != "search_pages":
            return ServiceResult(
                summary=f"web_search.{request.action_name} is not supported yet.",
                data={
                    "configured": bool(self.api_key),
                    "error": "unsupported_action",
                    "results": [],
                },
                status=ServiceResultStatus.UNSUPPORTED_ACTION,
            )

        query = normalize_query(request.parameters.get("query") or request.parameters.get("q"))
        if not query:
            return ServiceResult(
                summary="web_search needs a query.",
                data={
                    "configured": bool(self.api_key),
                    "error": "missing_query",
                    "results": [],
                },
                status=ServiceResultStatus.MISSING_INPUT,
            )

        if not self.api_key:
            return ServiceResult(
                summary="web_search is not configured. Set BRAVE_SEARCH_API_KEY.",
                data={
                    "configured": False,
                    "query": query,
                    "results": [],
                },
                status=ServiceResultStatus.NEEDS_CONFIG,
            )

        count = safe_count(request.parameters.get("count"))
        freshness = normalize_optional_string(request.parameters.get("freshness"))
        payload = self.fetch(query=query, count=count, freshness=freshness)
        if isinstance(payload, ServiceResult):
            return payload

        results = parse_brave_web_results(payload, limit=count)
        summary = (
            f'web_search returned {len(results)} result(s) for "{query}".'
            if results
            else f'web_search returned no results for "{query}".'
        )
        return ServiceResult(
            summary=summary,
            data={
                "configured": True,
                "provider": "brave",
                "query": query,
                "results": [result.as_dict() for result in results],
            },
            status=(
                ServiceResultStatus.SUCCESS
                if results
                else ServiceResultStatus.NO_RESULTS
            ),
        )

    def fetch(
        self,
        query: str,
        count: int,
        freshness: str | None = None,
    ) -> dict[str, object] | ServiceResult:
        params = {
            "q": query,
            "count": str(count),
            "result_filter": "web",
            "safesearch": "moderate",
            "text_decorations": "false",
        }
        if freshness:
            params["freshness"] = freshness

        url = f"{self.base_url}?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "Blob/0.1",
                "X-Subscription-Token": self.api_key,
            },
        )

        try:
            with self.opener(request, timeout=self.timeout_seconds) as response:
                status = int(getattr(response, "status", getattr(response, "code", 200)))
                body = response.read()
        except urllib.error.HTTPError as error:
            return search_error_result(
                summary=f"web_search failed with HTTP {error.code}.",
                error="http_error",
                status=error.code,
                detail=read_error_body(error),
                query=query,
            )
        except urllib.error.URLError as error:
            return search_error_result(
                summary="web_search could not reach Brave Search.",
                error="network_error",
                detail=str(error.reason),
                query=query,
            )
        except TimeoutError:
            return search_error_result(
                summary="web_search timed out.",
                error="timeout",
                query=query,
            )

        if status >= 400:
            return search_error_result(
                summary=f"web_search failed with HTTP {status}.",
                error="http_error",
                status=status,
                query=query,
            )

        try:
            decoded = body.decode("utf-8")
            payload = json.loads(decoded)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return search_error_result(
                summary="web_search returned unreadable data.",
                error="invalid_json",
                query=query,
            )

        if not isinstance(payload, dict):
            return search_error_result(
                summary="web_search returned an unexpected response.",
                error="invalid_response",
                query=query,
            )

        return payload


def normalize_query(value: object) -> str:
    query = " ".join(str(value or "").strip().split())
    words = query.split()[:50]
    return " ".join(words)[:400]


def normalize_optional_string(value: object) -> str | None:
    text = str(value or "").strip()
    return text or None


def safe_count(value: object) -> int:
    try:
        count = int(value or DEFAULT_SEARCH_COUNT)
    except (TypeError, ValueError):
        count = DEFAULT_SEARCH_COUNT

    return max(1, min(count, MAX_SEARCH_COUNT))


def parse_brave_web_results(
    payload: dict[str, object],
    limit: int = DEFAULT_SEARCH_COUNT,
) -> list[WebSearchResult]:
    web = payload.get("web")
    if not isinstance(web, dict):
        return []

    raw_results = web.get("results")
    if not isinstance(raw_results, list):
        return []

    results: list[WebSearchResult] = []
    for raw_result in raw_results:
        if not isinstance(raw_result, dict):
            continue

        title = clean_text(raw_result.get("title"))
        url = clean_text(raw_result.get("url"))
        if not title or not url:
            continue

        result = WebSearchResult(
            title=title,
            url=url,
            snippet=clean_text(raw_result.get("description")),
            source=source_from_result(raw_result, url),
            published_at=clean_text(
                raw_result.get("page_age")
                or raw_result.get("age")
                or raw_result.get("published")
            ),
        )
        results.append(result)

        if len(results) >= limit:
            break

    return results


def source_from_result(raw_result: dict[str, object], url: str) -> str:
    profile = raw_result.get("profile")
    if isinstance(profile, dict):
        name = clean_text(profile.get("name"))
        if name:
            return name

    host = urllib.parse.urlparse(url).netloc
    return host.removeprefix("www.")


def clean_text(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return ""

    return html.unescape(TAG_RE.sub("", text)).strip()


def search_error_result(
    summary: str,
    error: str,
    query: str,
    status: int | None = None,
    detail: str | None = None,
) -> ServiceResult:
    data: dict[str, object] = {
        "configured": True,
        "error": error,
        "query": query,
        "results": [],
    }
    if status is not None:
        data["status"] = status
    if detail:
        data["detail"] = detail

    return ServiceResult(
        summary=summary,
        data=data,
        status=ServiceResultStatus.FAILED,
    )


def read_error_body(error: urllib.error.HTTPError) -> str:
    try:
        return error.read().decode("utf-8", errors="replace")
    except Exception:
        return ""
