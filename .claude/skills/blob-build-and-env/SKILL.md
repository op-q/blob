---
name: blob-build-and-env
description: >
  Load for fresh-machine or broken-environment setup of the Blob repo: Python
  venv + pip install -e ., Node 22 / npm workspaces, pnpm for apps/web,
  Ollama install, SQLite init, .env bootstrap. Symptoms it fixes:
  ModuleNotFoundError, tests skipping (FastAPI missing), pnpm/corepack errors,
  web install failing on sharp, egg-info clutter, mobile deps not found,
  Ollama 500s on GPU machines. Triggers: "set up", "fresh machine", "clean
  clone", "install deps", "environment broken".
---

# Blob Build and Environment

Recreate the dev environment from scratch. Historical worked example: the full
Ubuntu setup on 2026-06-24 (save file row) — Node 22, pnpm 11.7.0, venv,
mobile/web deps, SQLite init, `npm run check` green. Verified 2026-07-03.

## When NOT to use this skill

- Environment works; you want to RUN something → `blob-run-and-operate`
- What an env var means → `blob-config-catalog`
- Which checks gate a commit → `blob-validation-and-qa`

## Version pins (verified 2026-07-03)

Python ≥3.12 (`pyproject.toml`) · Node 22 (`.nvmrc`, `engines`) ·
pnpm 11.7.0 (`apps/web/package.json packageManager`) · Expo ~54 / RN 0.81 ·
Next 16.2.9 · Electron 42.5.0.

## 1. Python server

```bash
cd <repo-root>
python3 --version                 # must be 3.12+
python3 -m venv .venv             # if .venv doesn't already exist
.venv/bin/python -m pip install -e .
```

- Installs fastapi, uvicorn[standard], psycopg[binary], cryptography, and the
  console scripts `assistant-server`, `assistant-api`, `assistant-doctor`.
- Success: `.venv/bin/assistant-doctor --help` (or run it plain) works.
- egg-info lands in `.build/` by design (`setup.cfg`); a stray
  `assistant_server.egg-info/` at root means you installed without setup.cfg —
  delete it (history: tracked egg-info was purged in `ea2aacb`).

**TRAP (verified 2026-07-03):** running tests with system `python3` silently
skips all HTTP-API tests — output reads `Ran 280 tests ... OK (skipped=10)`
because FastAPI isn't importable outside the venv
(`tests/test_http_api.py:26` skipUnless). Full coverage requires
`.venv/bin/python -m unittest discover -s tests` (expect ~0–5 skips, larger
total; exact counts drift — never trust stale numbers, see
`blob-validation-and-qa`).

## 2. Node / npm (mobile + desktop)

```bash
node --version        # v22.x — use nvm/apt per machine
npm install           # repo root; covers workspaces apps/mobile + apps/desktop
```

- `apps/mobile` deliberately has NO local node_modules (hoisted to root;
  `metro.config.js` watchFolders handles resolution). `apps/desktop` gets its
  own node_modules.
- Success: `npm run mobile:typecheck` and `npm run desktop:typecheck` pass.
- Failure "workspace not found": you're not at repo root.

## 3. pnpm (web ONLY — not an npm workspace)

```bash
corepack prepare pnpm@11.7.0 --activate
pnpm --dir apps/web install
```

- Rule: root stays npm-owned; web deps + `apps/web/pnpm-lock.yaml` are
  pnpm-managed (`AGENTS.md`). `pnpm-workspace.yaml` pre-approves the `sharp`
  build script (pnpm v11 requires explicit build approval).
- Success: `pnpm --dir apps/web typecheck` passes.
- Failure "corepack not found": enable corepack (`corepack enable`) or update Node.

## 4. Environment file

```bash
cp .env.example .env      # never commit; .gitignore covers .env*
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# paste as BLOB_ENCRYPTION_KEY in .env (required for connector credential storage)
```

Both entry points auto-load `.env` via `bootstrap.load_dotenv()` — no manual
export needed. Missing `BLOB_ENCRYPTION_KEY` fails LOUDLY on connector connect
(by design; see `blob-debugging-playbook` failure-log #2). For hosted work,
`.env.supabase.example` lists the CLI var names. Never write real values into
anything tracked.

## 5. Local database

SQLite auto-initializes at `data/assistant.sqlite3` on first run
(`ASSISTANT_DB_PATH` overrides). `python3 -m server.storage` initializes/seeds
it explicitly. No migration step needed locally — schema upgrades are additive
`ensure_column` calls at startup (`blob-architecture-contract`).

## 6. Ollama (preferred local brain — optional but intended)

```bash
# user-local install per ollama.com; then:
ollama pull llama3.2:3b        # small CPU-friendly default
# set OLLAMA_MODEL=llama3.2:3b in .env
```

**Conditional TRAP:** on machines with broken CUDA, Ollama 500-crashes every
call and Blob silently degrades to canned replies. Fix: run
`scripts/ollama-cpu.sh` (re-execs `ollama serve` with
`CUDA_VISIBLE_DEVICES=""`). Applies only to GPU-broken machines — probe by
checking Ollama's own logs / a direct `ollama run` before assuming.
Zero-key path: with no OLLAMA_MODEL and no OPENAI_API_KEY the server still
runs on the deterministic offline provider.

## 7. Supabase CLI (hosted ops only)

No global install; use `npx --yes supabase <cmd>` (pattern throughout
`docs/services/supabase.md` and `docs/CODEX_COMMANDS.md`). Needs
`.env.supabase` names filled (owner-provided).

## Verification ladder (prove the env works)

| Step | Command (repo root) | Success signal |
|---|---|---|
| 1 | `python3 -m server.assistant_api.doctor` | Setup report, no tracebacks; offline path OK with zero keys |
| 2 | `.venv/bin/python -m unittest discover -s tests` | `OK` with minimal skips |
| 3 | `npm run mobile:typecheck` | tsc exits 0 |
| 4 | `npm run desktop:typecheck` | tsc exits 0 |
| 5 | `pnpm --dir apps/web typecheck && pnpm --dir apps/web build` | Next build completes |
| all | `npm run check` | Chains 2(system-python variant)+3+4+5 — needs pnpm set up first |

Gate semantics and expected counts: `blob-validation-and-qa`.

## Provenance and maintenance

- Version pins: `cat .nvmrc; grep -n "requires-python\|packageManager" pyproject.toml apps/web/package.json`
- Workspaces: `grep -n -A3 workspaces package.json`
- Skip trap: `grep -n skipUnless tests/test_http_api.py`
- egg-info redirect: `cat setup.cfg`
- Fernet expectation: `grep -n "Fernet\|BLOB_ENCRYPTION_KEY" server/auth/encryption.py | head -5`
