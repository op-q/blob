#!/usr/bin/env node
// Sync Blob's mascot sprites from the single source of truth into every app.
//
// Source of truth:  assets/mascot/<NN-state>/blob_<state>_<variant>.png
// The per-state folders keep every sprite for one face_state together.
//
// Each app consumes static assets its own way (Expo/Metro require-bundles,
// Next serves public/, Electron+Vite serves public/), so we copy the masters
// into each app's native asset location instead of sharing an npm package.
// The copies are gitignored — edit only the masters in assets/mascot/.
//
// Usage: node scripts/sync-mascot.mjs   (or: npm run mascot:sync)

import { cpSync, rmSync, existsSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const source = resolve(repoRoot, "assets/mascot");

// Where each app expects to find the sprites. Add a new app by adding a line.
const targets = [
  "apps/mobile/assets/images/mascot",
  "apps/web/public/images/mascot",
  "apps/desktop/public/mascot",
];

if (!existsSync(source)) {
  console.error(`✗ source not found: ${source}`);
  process.exit(1);
}

// Don't copy the folder-keeping placeholders into the apps.
const filter = (src) => !src.endsWith(".gitkeep");

for (const rel of targets) {
  const dest = resolve(repoRoot, rel);
  rmSync(dest, { recursive: true, force: true }); // drop stale/removed sprites
  mkdirSync(dest, { recursive: true });
  cpSync(source, dest, { recursive: true, filter });
  console.log(`✓ ${rel}`);
}

console.log(`\nSynced mascot sprites from assets/mascot → ${targets.length} apps.`);
