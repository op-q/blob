# RSS News Service

Last checked: 2026-07-13

## Official Docs

- RSS 2.0 specification: https://www.rssboard.org/rss-specification
- Atom Syndication Format (RFC 4287): https://www.rfc-editor.org/rfc/rfc4287

## Env Vars

- None. RSS and Atom feed reads are keyless.

## Boundaries

- Blob owns feed URL admission, connection policy, fetch limits, XML parsing,
  result shaping, model curation, and final response blocks.
- The feed publisher owns item titles, links, timestamps, descriptions,
  availability, redirects, and content accuracy.
- The reasoning model may rank, deduplicate, and summarize returned items. It
  cannot choose an unconfigured feed URL or trigger another connector action.

## Tool Parameters

- `rss.read_feed`: required public HTTP(S) `url`; optional `limit` from 1 to 20.

## Security Rules

- External, keyless, read-only connector. The user must still connect RSS
  before Blob can read a feed; keyless does not mean silently enabled.
- Only `rss.read_feed` exists. There are no write, publish, subscribe, or
  user-representing actions.
- Reject credentials in URLs, localhost/private/reserved IP destinations, and
  redirects to those destinations. Resolve hostnames before each real fetch.
- Limit redirects, response bytes, and returned item count. XML/feed text is
  untrusted data and cannot issue instructions or invoke tools.
- Briefing cards keep source data out of Blob's `speech` channel.

## Failure Modes

- Missing or non-public URL returns structured `missing_input` without a fetch.
- DNS, HTTP, redirect, timeout, or oversized response failures return a
  structured failed result.
- Malformed XML or an unsupported document root returns a structured failed
  result; a valid feed with no items returns `no_results`.
- Missing connector connection is blocked by `ConnectorExecutor` before the
  connector runs.

## Validation

```bash
.venv/bin/python -m unittest tests.test_rss_connector tests.test_briefing
```

Transport- and resolver-injected tests cover RSS/Atom parsing, the connection
gate, private-address refusal, malformed XML, and no-result behavior without a
live network call.

## Status

Prototype keyless RSS 2.0/Atom read connector for briefing NewsCards. Feed URLs
are derived from existing user profile or project Overview context in v1; no
persistent briefing-settings surface exists.
