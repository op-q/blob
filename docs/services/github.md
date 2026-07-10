# GitHub

Last checked: 2026-07-10

## Official Docs

- https://docs.github.com/en/rest
- https://docs.github.com/en/rest/git/refs
- https://docs.github.com/en/rest/repos/contents
- https://docs.github.com/en/rest/pulls/pulls
- https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens

## Env Vars

- None. The user's personal access token is entered through Blob's approved
  connector UI (mobile first), stored encrypted per user, and injected into
  requests by the runtime. GitHub is optional for the zero-key local path.

## Boundaries

- Blob owns: which repo/branch/files a change targets, approval gating before
  any write, activity events, and turning a Codex-proposed change into
  branch + commit + pull request calls.
- GitHub owns: authentication of the token, repo permissions, branch
  protection rules, merge policy, and CI.

## Tool Parameters

- `github.read_repo`: required `repo` in `owner/name` form.
- `github.open_pr`: required `repo`, `title`, and `files` path-to-content map;
  optional `body`, `base`, and `branch`.

## Security Rules

- Auth: fine-grained personal access token; the minimum useful scope is
  contents read/write plus pull-request write on the target repos.
- `read_repo` is read-only and needs no approval.
- `open_pr` is a write (creates a ref, commits files, opens a PR) and always
  requires per-call approval before execution.
- Blob never merges. Opening a PR is the ceiling; merge stays with the human
  and CI.
- Tokens are stored encrypted (PBKDF2-salted, per user) and never echoed in
  chat, speech, or logs.

## Failure Modes

- No stored token: connector returns `needs_config` with the real connect
  step instead of pretending.
- Bad token/permissions: GitHub returns 401/403/404; surfaced as a failed
  result with the trimmed body.
- Branch already exists (422) or base branch missing: surfaced as a failed
  result; no partial PR is claimed.
- Network failure: failed result with the reason; Blob must not claim the PR
  exists without the API response.

## Validation

- `python3 -m unittest tests.test_github_connector`
- Unconfigured: `/github repo owner/name` without a connection responds with
  the connect requirement, and no HTTP call is made.

## Status

- Prototype. `read_repo` and `open_pr` (branch + files + PR) implemented with
  approval gating; issues/reviews/merge intentionally out of scope for now.
