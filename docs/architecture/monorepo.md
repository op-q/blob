# Monorepo Shape

Nova starts as a small monorepo because the mobile app and backend need to share the same product language.

## Current Packages

```text
apps/mobile
packages/contracts
```

## Planned Packages

```text
apps/api
apps/worker
packages/ui
packages/config
```

## Rule

Only add a package when there is a real boundary. The app should feel simple, and the repo should match that.
