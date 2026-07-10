# Codex

Last checked: 2026-07-10

## Official Docs

- https://developers.openai.com/codex/cloud
- https://developers.openai.com/codex/cloud/environments
- https://developers.openai.com/codex/integrations/github
- https://developers.openai.com/codex/cli
- https://developers.openai.com/codex/sdk

## Env Vars

- None required for Codex web/cloud when the user connects GitHub through
  Codex's own web setup.
- `OPENAI_API_KEY`: optional user-provided connector credential for Blob's
  current `codex_cloud` connector path. This key is for delegated coding work,
  not Blob's reasoning brain.

## Boundaries

- Blob owns: project context, task packet shape, whether a task is allowed,
  approval policy, run logs, result interpretation, and whether GitHub writes
  are allowed through Blob's own GitHub connector.
- Codex owns: hosted coding-agent execution in Codex cloud/web, local CLI/app
  execution when running on a user's machine, and Codex's own GitHub PR/review
  integrations when the user has connected GitHub there.
- GitHub owns: repository authorization, branch protection, pull request
  permissions, CI, and merge policy.

## Tool Parameters

- `codex_cloud.ask_code`: required `prompt`; optional `model` override.
- `codex_cloud.submit_task`: required `task`; optional `context` and `model`.
- `codex_cloud.check_key`: no parameters.

## Security Rules

- Codex web/cloud can work without the user's local computer when the user has
  connected GitHub in Codex and configured the repository environment. Codex
  checks out the repo in a hosted container, runs setup/checks there, edits
  files, shows a diff, and can open a pull request through its GitHub
  integration.
- Blob must not treat a Codex connector key as Blob's reasoning provider.
- Blob must not claim Codex changed code, ran checks, or opened a pull request
  unless a real Codex result or GitHub response exists.
- Opening or updating a PR is a write and requires explicit approval unless a
  narrower future standing permission says otherwise.
- Secrets must never be collected in chat or written to logs. User keys enter
  through approved connect flows only.

## Failure Modes

- Codex not connected in Blob: `/codex ...` should return a connect-required
  response and avoid leaking the internal `codex_cloud` id in user-facing
  speech.
- Codex web/cloud not connected to GitHub: the user must connect GitHub in
  Codex before cloud tasks can read repos or open PRs there.
- Missing repository environment or failing setup script: Codex may be unable
  to install dependencies or run validation; Blob should report this as a
  blocker, not as completed work.
- No proposed change available: GitHub PR creation must not run; Blob should
  ask for Codex output or a concrete file diff first.
- Network/provider failures: Blob should separate provider failure from routing
  failure in logs and speech.

## Validation

- Blob routing: `/codex <small prompt>` without a connected key returns a
  clean connect-required response.
- Blob project flow: from a current project, "use Codex for this task" should
  create or dispatch a bounded task packet tied to that project.
- GitHub handoff: once a Codex result contains proposed file changes, Blob can
  route "open a PR" through the GitHub connector under approval.
- Codex web/cloud manual check: in `https://chatgpt.com/codex`, confirm GitHub
  is connected, choose the target repo/environment, submit a small task, review
  the diff, and open a PR.

## Status

- Prototype in Blob. `/codex` command routing exists, natural-language Codex
  key-health phrases now route through the server-owned `codex_cloud.check_key`
  probe when connected, and unconnected status/key questions return the real
  connect step without reaching the model.
- Project -> Codex -> GitHub PR orchestration is integration-tested with fakes;
  the live MVP demo still needs owner-provided OpenAI and GitHub credentials,
  plus validation of the Codex web/cloud no-local-computer path.
