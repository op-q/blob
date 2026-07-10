"""Agent preflight: the end-of-session gate any coding agent can run and obey.

Extends the autopilot never-touch guard (server/autopilot/guardrails.py) to
EVERY agent session, plus the repo's paired-file duties and the validation
ladder — enforced in code, not prompts, so it works no matter how capable
the agent is.

Usage (from anywhere; the script chdirs to the repo root):

    .venv/bin/python scripts/agent_preflight.py            # standard gate
    .venv/bin/python scripts/agent_preflight.py --full     # + npm run check
    .venv/bin/python scripts/agent_preflight.py --no-tests # hygiene only
    .venv/bin/python scripts/agent_preflight.py --owner-approved AGENTS.md

`--owner-approved <path>` (repeatable) downgrades a protected-path FAIL to a
warning for edits the owner explicitly sanctioned (for example a plan file's
doc duty). Using it is a statement: name that grant in your save-file row.

Exit codes: 0 = pass (warnings allowed), 1 = failures, 2 = the script itself
could not run its safety checks (treat as failure, never as permission).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

FAIL = "FAIL"
WARN = "WARN"
OK = "ok"


class SafetyCheckError(RuntimeError):
    """Raised when preflight cannot run a mechanical safety check."""


RULES_FOOTER = """\
The five rules past incidents keep teaching (full history: docs/saves/):
1. Never claim success without the real result in hand; failed checks go in
   your save row exactly as they failed.
2. Work stays local on dev or a topic branch unless the owner authorized the
   remote action; every push, PR, merge, or branch deletion needs its own grant.
3. Owner-gated files (.env*, AGENTS.md, migrations, autopilot policy) are
   edited only with a named owner grant — say the grant in your save row.
4. Docs move with behavior in the same change: checklist box, save-file
   Recent Message Log row, and any plan file you worked from get updated.
5. Weird runtime behavior is usually an old incident: read
   the blob-debugging-playbook skill before declaring anything new."""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="also run npm run check")
    parser.add_argument("--no-tests", action="store_true", help="skip the unittest suite")
    parser.add_argument(
        "--owner-approved",
        action="append",
        default=[],
        metavar="PATH",
        help="protected path the owner explicitly approved this session",
    )
    args = parser.parse_args()

    os.chdir(REPO_ROOT)
    sys.path.insert(0, str(REPO_ROOT))
    try:
        from server.autopilot.guardrails import is_protected_path, normalize_repo_path
    except Exception as exc:  # never run without the guard
        print(f"FATAL: cannot import server/autopilot/guardrails.py ({exc}).")
        print("The preflight refuses to run without the never-touch guard.")
        return 2

    results: list[tuple[str, str]] = []

    def record(level: str, message: str) -> None:
        results.append((level, message))

    try:
        check_branch_hygiene(record)
        changed = collect_changed_paths()
        check_protected_paths(
            record,
            changed,
            args.owner_approved,
            is_protected_path,
            normalize_repo_path,
        )
        check_paired_duties(record, changed)
        suite_summary = "not run (--no-tests)"
        if not args.no_tests:
            suite_summary = run_test_suite(record)
        typecheck_summary = maybe_run_typechecks(record, changed, args.full)
    except SafetyCheckError as exc:
        print(f"FATAL: {exc}")
        return 2

    print("\n=== agent preflight report ===")
    for level, message in results:
        print(f"[{level}] {message}")

    failures = [m for level, m in results if level == FAIL]
    warnings = [m for level, m in results if level == WARN]
    today = _dt.date.today().isoformat()
    print("\n--- paste-into-save-row block ---")
    print(
        f"Preflight {today}: {'FAILED' if failures else 'passed'} "
        f"({len(failures)} failures, {len(warnings)} warnings); "
        f"{len(changed)} changed paths; suite: {suite_summary}; "
        f"typechecks: {typecheck_summary}."
    )
    print("---------------------------------\n")
    print(RULES_FOOTER)
    return 1 if failures else 0


def check_branch_hygiene(record) -> None:
    branch = git_output(["rev-parse", "--abbrev-ref", "HEAD"]).strip()
    if branch in {"HEAD", "main"}:
        record(
            FAIL,
            f"On protected or detached branch {branch!r}; work on dev or a topic "
            "branch from dev (AGENTS.md Branch Workflow).",
        )
    elif branch == "dev":
        record(OK, "On dev (owner/integration lane).")
    else:
        record(OK, f"On topic branch {branch!r}.")

    worktrees = [
        line for line in git_output(["worktree", "list"]).splitlines() if line.strip()
    ]
    if len(worktrees) > 1:
        nested = []
        for line in worktrees:
            path = Path(line.split(maxsplit=1)[0]).resolve()
            if path != REPO_ROOT and REPO_ROOT in path.parents:
                nested.append(str(path))
        if nested:
            record(
                FAIL,
                "Worktree(s) inside the repository can leak into commits: "
                + ", ".join(nested)
                + ". Move them outside the repository (incident 547ba03).",
            )
        else:
            record(
                WARN,
                f"{len(worktrees)} git worktrees active; remove temporary worktrees "
                "after their tasks are integrated.",
            )

    upstream = git_output(
        ["for-each-ref", "--format=%(upstream:short)", f"refs/heads/{branch}"]
    ).strip()
    if upstream:
        unpushed = git_output(["log", "--oneline", f"{upstream}..HEAD"]).strip()
    else:
        unpushed = ""
        if branch not in {"HEAD", "main", "dev"}:
            record(
                WARN,
                f"Topic branch {branch!r} has no upstream — normal before its first "
                "authorized push.",
            )
    if unpushed:
        record(
            WARN,
            f"{len(unpushed.splitlines())} local commit(s) not on {upstream} — fine "
            "(never push without a fresh explicit grant), just say so in the save row.",
        )


def collect_changed_paths() -> list[str]:
    paths: list[str] = []
    for line in git_output(["status", "--porcelain"]).splitlines():
        if not line.strip():
            continue
        entry = line[3:].strip()
        if " -> " in entry:  # rename/copy: check both old and new sides
            old, new = entry.split(" -> ", 1)
            paths.extend([clean_status_path(old), clean_status_path(new)])
        else:
            paths.append(clean_status_path(entry))
    return paths


def clean_status_path(path: str) -> str:
    return path.strip().strip('"')


def check_protected_paths(
    record, changed, approved, is_protected_path, normalize_repo_path
) -> None:
    approved_normalized = {normalize_repo_path(path) for path in approved}
    hits = [path for path in changed if is_protected_path(path)]
    if not hits:
        record(OK, "No owner-gated paths in the working diff.")
        return
    for path in hits:
        normalized = normalize_repo_path(path)
        if normalized in approved_normalized:
            record(
                WARN,
                f"Owner-gated path modified WITH declared approval: {normalized}. Name the "
                "grant (which plan/instruction sanctioned it) in your save row.",
            )
        else:
            record(
                FAIL,
                f"Owner-gated path modified: {normalized}. These need explicit owner "
                "approval (docs/product/autopilot.md never-touch list). Revert it, "
                "or if the owner truly sanctioned this edit, rerun with "
                f"--owner-approved {normalized} and record the grant in your save row.",
            )


def check_paired_duties(record, changed) -> None:
    changed_set = set(changed)

    def any_under(prefix: str) -> bool:
        return any(path.startswith(prefix) for path in changed_set)

    personality_code = "server/assistant_api/personality.py" in changed_set
    personality_doc = "docs/personality/blob.md" in changed_set
    if personality_code != personality_doc:
        record(
            WARN,
            "Personality paired-file duty: personality.py and "
            "docs/personality/blob.md change together (AGENTS.md Personality Rules).",
        )

    new_migrations = [
        path for path in changed_set if path.startswith("supabase/migrations/")
    ]
    if new_migrations and "server/storage/database.py" not in changed_set:
        record(
            WARN,
            "Migration changed without server/storage/database.py — SQLite and "
            "Supabase schemas must stay conceptually aligned.",
        )

    if any_under("server/connectors/") and not any_under("docs/services/"):
        record(
            WARN,
            "Connector code changed without a docs/services/ doc change — a service "
            "doc must exist/update before enabling a real connector.",
        )

    behavior_change = any(
        path.startswith(("server/", "apps/", "scripts/")) for path in changed_set
    )
    tests_change = any_under("tests/")
    if behavior_change and not tests_change:
        record(
            WARN,
            "Server/app code changed with no tests/ change — behavior changes must "
            "add or update tests (AGENTS.md Coding Rules).",
        )

    if changed_set and "docs/saves/current-handoff.md" not in changed_set:
        record(
            WARN,
            "Non-empty diff but no save-file update — append a Recent Message Log row to "
            "docs/saves/current-handoff.md before you stop.",
        )


def run_test_suite(record) -> str:
    venv_python = REPO_ROOT / ".venv" / "bin" / "python"
    using_venv = venv_python.exists()
    python = str(venv_python) if using_venv else sys.executable
    if not using_venv:
        record(
            WARN,
            "No .venv found; running the suite with the current interpreter — "
            "optional-dependency tests will SKIP (known skip trap; ~24 skips is "
            "normal outside the venv, 0 inside it).",
        )
    command = [python, "-m", "unittest", "discover", "-s", "tests"]
    try:
        proc = subprocess.run(
            command,
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
            timeout=600,
        )
    except subprocess.TimeoutExpired:
        summary = "unittest discover timed out after 600s"
        record(
            FAIL,
            f"Test suite failed: {summary}. Fix or report exactly this in your save row.",
        )
        return summary
    output = "\n".join(part for part in (proc.stdout, proc.stderr) if part)
    tail = output.strip().splitlines()
    summary_line = next(
        (line for line in reversed(tail) if line.startswith(("OK", "FAILED"))), ""
    )
    ran_line = next((line for line in tail if line.startswith("Ran ")), "Ran ? tests")
    skips = 0
    skip_match = re.search(r"skipped=(\d+)", summary_line)
    if skip_match:
        skips = int(skip_match.group(1))
    summary = f"{ran_line}; {summary_line or 'no summary line'}"
    if proc.returncode != 0:
        record(
            FAIL,
            f"Test suite failed: {summary}. Fix or report exactly this in your save row.",
        )
    elif using_venv and skips:
        record(
            WARN,
            f"Suite green but {skips} skipped INSIDE the venv (expected 0) — a "
            "dependency went missing; check blob-validation-and-qa's skip trap.",
        )
    else:
        record(OK, f"Test suite: {summary}")
    return summary


def maybe_run_typechecks(record, changed, full: bool) -> str:
    client_changed = any(path.startswith("apps/") for path in changed)
    if not full:
        if client_changed:
            record(
                WARN,
                "apps/ code changed but typechecks were not run — rerun with --full "
                "(or run npm run check yourself) before calling this done.",
            )
        return "not run"
    try:
        proc = subprocess.run(
            ["npm", "run", "check"],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
            timeout=900,
        )
    except subprocess.TimeoutExpired:
        record(FAIL, "npm run check timed out after 900s.")
        return "npm run check timed out"
    if proc.returncode != 0:
        output = "\n".join(part for part in (proc.stdout, proc.stderr) if part)
        tail = "\n".join(output.strip().splitlines()[-5:])
        record(FAIL, f"npm run check failed:\n{tail}")
        return "npm run check FAILED"
    record(OK, "npm run check passed (server suite + mobile/desktop/web typechecks).")
    return "npm run check passed"


def git_output(args: list[str]) -> str:
    try:
        proc = subprocess.run(
            ["git", *args], capture_output=True, text=True, cwd=REPO_ROOT, timeout=60
        )
    except subprocess.TimeoutExpired as exc:
        raise SafetyCheckError(f"git {' '.join(args)} timed out after 60s.") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        suffix = f": {detail}" if detail else ""
        raise SafetyCheckError(f"git {' '.join(args)} failed{suffix}")
    return proc.stdout


if __name__ == "__main__":
    sys.exit(main())
