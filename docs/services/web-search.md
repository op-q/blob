# Web Search Service

Last checked: 2026-07-10

## Official Docs

- Brave Search API docs: https://api-dashboard.search.brave.com/app/documentation
- Get started: https://api-dashboard.search.brave.com/app/documentation/web-search/get-started
- Web search reference: https://api-dashboard.search.brave.com/api-reference/web/search/get

## Endpoint And Actions

- Connector name: `web_search`. First action: `search_pages`.
- Calls `GET /res/v1/web/search` with the `X-Subscription-Token` header.
- `q` is required and cannot be empty.
- `count` is capped by Brave at 20; Blob caps terminal output lower.
- `result_filter=web` scopes this first connector to page results.

## Tool Parameters

- `web_search.search_pages`: required `query`; optional `count` from 1 to 5
  and provider-supported `freshness` filter.

## Env Vars

- `BRAVE_SEARCH_API_KEY`: server-only key for Brave Search.

## Boundaries

- Blob owns query shaping, connector policy, result formatting, and final speech.
- Brave owns web search results and provider-side rate limits.
- The model must not claim search results unless the `web_search` connector
  returned a result.

## Security Rules

- Optional connector. The zero-key local server must run without this key.
- Read-only action: `web_search.search_pages`.
- No approval required for read-only search.
- Do not expose the Brave key to mobile or web clients.

## Failure Modes

- Missing key: return configured=false and no results.
- Missing query: return a safe connector error.
- Network/HTTP failure: return a structured connector error.
- Invalid provider response: return a structured connector error.

## Terminal Usage

```text
search <query>
web search <query>
```

Results are source-shaped: title, url, snippet, source, and a published date when
Brave returns one. Blob may say it searched only when the connector returns a real
result object; if it is missing, unconfigured, timed out, or rate limited, Blob
must say so plainly and show URLs so the user can inspect sources.

## Validation

```bash
python3 -m unittest tests.test_web_search_connector
```

Without `BRAVE_SEARCH_API_KEY`, the connector should fail closed with an
unconfigured result. Manual smoke test after setting the key:

```bash
python3 -m server.assistant_api
# then: blob → search Brave Search API docs
```

## Status

Prototype read-only connector. Only page search is implemented; news, image,
video, local, and rich endpoints are future actions. No activity event,
persistent history, or user-level rate limit exists yet.
