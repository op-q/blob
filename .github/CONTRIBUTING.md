# Contributing

Thanks for helping Blob become a safer and more useful companion.

## Before You Start

1. Read [`README.md`](../README.md) for the project shape and local setup.
2. Read [`AGENTS.md`](../AGENTS.md) for the architecture and safety contracts.
3. Check existing issues and pull requests before opening overlapping work.
4. For substantial changes, open an issue first so scope and behavior can be
   agreed before implementation.

## Development Workflow

`main` is the release branch and `dev` is the integration branch.

1. Fork the repository.
2. Create a short-lived branch from current `dev`.
3. Use one of `feat/`, `fix/`, `docs/`, `refactor/`, `test/`, `chore/`, or
   `ci/`, followed by a short description.
4. Make one coherent change and include tests for behavior changes.
5. Update relevant documentation with the code.
6. Open a pull request targeting `dev`.

Please do not include secrets, generated caches, runtime databases, unrelated
formatting changes, or production credentials.

## Architecture and Safety

Blob is server-first. Clients render the server-owned response contract; the
reasoning model does not own permissions, tools, billing, identity, or
execution.

Changes affecting authentication, authorization, connector scopes, approval
rules, billing, migrations, data deletion, or production deployment need
especially clear rationale and security-focused review. Connector actions must
continue to run through `ConnectorExecutor`.

## Validation

Run the complete local check:

```bash
npm run check
```

For web or desktop changes, also run the relevant production build:

```bash
pnpm --dir apps/web build
npm run desktop:build
```

The Python suite uses `unittest`; tests must not call real external services or
models.

## Pull Requests

Explain:

- the problem and why it matters;
- the solution and important tradeoffs;
- exact validation performed;
- security, compatibility, migration, or deployment implications;
- anything intentionally left for follow-up.

Prefer small thematic commits with plain-sentence messages. By contributing,
you agree that your contribution is licensed under the repository's
[Apache License, Version 2.0](../LICENSE).

All contributors must follow the [Code of Conduct](CODE_OF_CONDUCT.md).
