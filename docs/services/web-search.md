# Web Search Service

Last checked: 2026-06-15

## Official Docs

- Brave Search API docs: https://api-dashboard.search.brave.com/app/documentation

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

## Validation

```bash
python3 -m unittest tests.test_web_search_connector
```

Without `BRAVE_SEARCH_API_KEY`, the connector should fail closed with an
unconfigured result.

## Status

Prototype read-only connector.
