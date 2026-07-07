# Docs Organization Plan

Status: proposed
Created: 2026-07-07

The owner wants docs split and organized more deliberately. Do this as a
planned cleanup, not as a drive-by reshuffle, because many files are referenced
from `AGENTS.md`, `CLAUDE.md`, skills, tests, and scripts.

## Goals

- [x] Create `docs/plans/` for full AI-generated plans.
- [x] Keep plan progress tracked with `[ ]` / `[x]`.
- [x] Add `docs/users/` for durable user/developer working-memory notes.
- [ ] Split `docs/checklist.md` into smaller milestone files.
- [ ] Keep `docs/checklist.md` as a short index/current-sprint mirror.
- [ ] Update `docs/README.md` after any doc move.
- [ ] Sweep references after any move or rename.

## Proposed Layout

```text
docs/
  architecture/
  dev/
  personality/
  plans/
    mobile-first-mvp-plan-2026-07-07.md
    docs-organization-plan-2026-07-07.md
  product/
  rules/
  saves/
  services/
  users/
    README.md
    l-lifbom/
      memory.md
    templates/
      memory.md
  validation/
  checklist.md
```

## Checklist Split Proposal

- [ ] `docs/checklists/current-sprint.md`
  - current top priority work
  - owner-gated items clearly marked
- [ ] `docs/checklists/milestone-01-baseline.md`
- [ ] `docs/checklists/milestone-02-memory.md`
- [ ] `docs/checklists/milestone-03-live-loop.md`
- [ ] `docs/checklists/milestone-04-mobile.md`
- [ ] `docs/checklists/milestone-05-connectors.md`
- [ ] `docs/checklists/milestone-06-doer-loop.md`
- [ ] `docs/checklists/milestone-07-dynamic-connectors.md`
- [ ] `docs/checklists/milestone-08-token-aware-delegation.md`
- [ ] `docs/checklists/milestone-09-autopilot.md`
- [ ] `docs/checklist.md`
  - becomes the compact index and current sprint pointer
  - no long historical checklist body once split is complete

## Move Rules

- [ ] Move one doc group at a time.
- [ ] Run `rg` for every moved filename and update references in the same
  change.
- [ ] Update `docs/README.md` in the same change.
- [ ] Do not rename `CODEX_COMMANDS.md` or `SERVICE_DOCS.md` until doing the
  known-cleanup reference sweep.
- [ ] After meaningful docs movement, add a row to
  `docs/saves/blob-version-history.md`.

## Open Questions

- [ ] Should `docs/saves/` keep only session handoffs, with all plans moved to
  `docs/plans/`?
- [ ] Should validation reports stay under `docs/validation/`, or should live
  manual-test recipes split into `docs/runbooks/` later?
- [ ] Should `docs/users/` stay in the repo long-term, or move to a private
  personal repo if it accumulates sensitive workflow details?
