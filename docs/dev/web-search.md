# Web Search

Last checked: 2026-06-14 Europe/Stockholm.

Blob's first web search connector is a read-only server connector backed by
Brave Search.

## Official Docs

- Brave Web Search overview: https://api-dashboard.search.brave.com/app/documentation/web-search/get-started
- Brave Web Search API reference: https://api-dashboard.search.brave.com/api-reference/web/search/get

Checked implementation details:

- Web search uses `GET /res/v1/web/search`.
- Auth uses the `X-Subscription-Token` header.
- `q` is required and cannot be empty.
- `count` is capped by Brave at 20; Blob caps terminal output lower.
- `result_filter=web` keeps this first connector scoped to page results.

## Blob Usage

Connector name:

```text
web_search
```

First action:

```text
search_pages
```

Terminal commands:

```text
search <query>
web search <query>
```

The connector returns source-shaped results:

- title
- url
- snippet
- source
- published date when Brave returns one

Blob can say it searched only when this connector returns a real result object.
If the connector is missing, unconfigured, timed out, or rate limited, Blob must
say that plainly.

## Source Of Truth

- Brave owns the web index and API response.
- Blob owns connector policy, env configuration, result formatting, activity
  logging, and future approval/rate-limit gates.
- The model does not own search execution.

## Env Vars

Server-only:

```text
BRAVE_SEARCH_API_KEY
```

Do not expose this key to Expo, web clients, Notion, GitHub issues, or chat
transcripts.

## Security

- Read-only connector.
- No approval is required for normal page search.
- The key stays server-side.
- Search results must be shown with URLs so the user can inspect sources.
- Future mobile/web routes should rate-limit search requests before public use.
- Future background routines should log visible activity for each search.

## Current Limits

- Only page search is implemented.
- News, image, video, local, rich, and LLM-context endpoints are future actions.
- No activity event is emitted yet.
- No persistent search history is stored yet.
- No user-level search rate limit exists yet.

## Validation

Run unit tests:

```bash
python3 -m unittest discover -s tests
```

Manual terminal smoke test after setting `BRAVE_SEARCH_API_KEY`:

```bash
python3 -m server.assistant_api
```

Then:

```text
blob
search Brave Search API docs
```
