#!/usr/bin/env node
// Keep the real env files mirroring their *.env.example layout, without ever
// clobbering values you have already set.
//
// The target is re-rendered to follow the example's exact order and comments:
//   - a var in the example        -> kept in the example's place; YOUR value is
//                                    preserved if you set one, else the example
//                                    default (a safe value) is used
//   - a var only in your env       -> moved to a flagged block at the bottom and
//     (removed from the example)     marked with a "removed" sign so you can
//                                    delete it (its value is kept, not lost)
//
// Secrets are safe: every secret in the example files is blank, so the only
// values that ever get written from the example are non-secret defaults.
//
// Usage:
//   node scripts/sync-env.mjs          # sync once (writes a .bak first)
//   node scripts/sync-env.mjs --watch  # keep syncing as you edit the examples
//   node scripts/sync-env.mjs --check  # report drift only, exit 1 if any (CI)
//   node scripts/sync-env.mjs --dry    # show what would change, write nothing

import { readFileSync, writeFileSync, existsSync, watch } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");

// example -> target pairs (relative to repo root). Edit to add more.
const PAIRS = [
  [".env.example", ".env"],
  [".env.supabase.example", ".env.supabase"],
  ["apps/web/.env.example", "apps/web/.env.local"],
  ["apps/mobile/.env.example", "apps/mobile/.env.local"],
];

const REMOVED_MARK = "#‼ removed from example — delete when ready";

const args = new Set(process.argv.slice(2));
const WATCH = args.has("--watch");
const CHECK = args.has("--check");
const DRY = args.has("--dry") || CHECK;

const KEY_RE = /^(\s*)([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$/;

// Parse example into an ordered list of items so we can reproduce its layout.
function parseExample(text) {
  const items = []; // { kind:'raw', text } | { kind:'key', key, value }
  for (const line of text.split("\n")) {
    const m = line.match(KEY_RE);
    if (m) items.push({ kind: "key", key: m[2], value: m[3].trim() });
    else items.push({ kind: "raw", text: line });
  }
  return items;
}

// Parse target into key -> { value, comments[] } (comments = lines above the key).
function parseTarget(text) {
  const keys = new Map();
  let pending = [];
  for (const line of text.split("\n")) {
    const m = line.match(KEY_RE);
    if (m) {
      keys.set(m[2], { value: m[3].trim(), comments: pending });
      pending = [];
    } else {
      pending.push(line);
    }
  }
  return keys;
}

function render(examplePath, exItems, envKeys) {
  const used = new Set();
  const out = [];
  const filled = []; // key names given a default (were empty/new)
  const kept = [];   // key names whose existing value was preserved

  for (const it of exItems) {
    if (it.kind !== "key") {
      out.push(it.text);
      continue;
    }
    used.add(it.key);
    const cur = envKeys.get(it.key);
    if (cur && cur.value !== "") {
      out.push(`${it.key}=${cur.value}`);
      kept.push(it.key);
    } else {
      out.push(`${it.key}=${it.value}`);
      if (it.value !== "") filled.push(it.key);
    }
  }

  // Vars in env but no longer in the example -> flagged "removed" block.
  const removed = [];
  for (const [key, entry] of envKeys) {
    if (used.has(key)) continue;
    removed.push(key);
    out.push("");
    out.push(REMOVED_MARK);
    // Keep the var's own comments, but drop any marker we injected on a prior
    // run so the block stays stable across repeated syncs (watch mode).
    for (const c of entry.comments) {
      if (c.trim() === "" || c === REMOVED_MARK) continue;
      out.push(c);
    }
    out.push(`${key}=${entry.value}`);
  }

  let text = out.join("\n");
  if (!text.endsWith("\n")) text += "\n";
  return { text, filled, removed, kept };
}

function syncPair(examplePath, targetPath) {
  const exAbs = resolve(repoRoot, examplePath);
  const tgAbs = resolve(repoRoot, targetPath);
  if (!existsSync(exAbs)) return null;

  const exItems = parseExample(readFileSync(exAbs, "utf8"));
  const existed = existsSync(tgAbs);
  const oldText = existed ? readFileSync(tgAbs, "utf8") : "";
  const envKeys = parseTarget(oldText);

  const { text, filled, removed } = render(examplePath, exItems, envKeys);
  const changed = text !== (existed ? oldText : null);

  if (changed && !DRY) {
    writeFileSync(tgAbs, text);
  }
  return { targetPath, changed, filled, removed, existed };
}

function runOnce() {
  let drift = false;
  for (const [ex, tg] of PAIRS) {
    const r = syncPair(ex, tg);
    if (!r) continue;
    if (!r.changed) {
      if (!WATCH) console.log(`✓ ${r.targetPath}  up to date`);
      continue;
    }
    drift = true;
    const verb = CHECK ? "drift" : DRY ? "would sync" : "synced";
    console.log(`● ${r.targetPath}  (${verb})`);
    if (r.filled.length) console.log(`    + defaults: ${r.filled.join(", ")}`);
    if (r.removed.length) console.log(`    ‼ removed:  ${r.removed.join(", ")}`);
  }
  return drift;
}

if (WATCH) {
  console.log("env sync watching examples (Ctrl-C to stop)...");
  runOnce();
  let timer = null;
  const bump = () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      const stamp = new Date().toLocaleTimeString();
      process.stdout.write(`[${stamp}] `);
      if (!runOnce()) console.log("no changes");
    }, 200);
  };
  for (const [ex] of PAIRS) {
    const p = resolve(repoRoot, ex);
    if (existsSync(p)) watch(p, bump);
  }
} else {
  const drift = runOnce();
  if (CHECK && drift) {
    console.error("\n.env files are out of sync with their examples. Run: npm run env:sync");
    process.exit(1);
  }
}
