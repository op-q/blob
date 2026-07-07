"""Scripted terminal shakeout runner.

Feeds probe conversations into the terminal prototype the shakeout way:
an isolated SQLite database under /tmp, one gitignored chat-log directory
per conversation, and the offline provider forced unless --live is given.
Then it reads the JSONL chat log back and checks each turn against the
probe file's expectations, so routing claims stay traceable to log lines
(see docs/validation/ai-test-logging-manual.md).

Probe file format (docs/validation/probes/*.txt):

    # comment
    blob
    create a project called code ;; source=server project=code
    what time is it? ;; source=server speech~=:

One user line per line. Expectations follow " ;; " as space-separated
key=value checks:

    source=server|model|directed|<exact>   response_source class
    project=<name>|null                    current_project field
    needs_connect=<name>|null              needs_connect field
    speech~=<substring>                    substring of speech (no spaces)
    content~=<substring>                   substring of content (no spaces)

"quit" is appended automatically. Runs are sequential; each probe file is
one conversation with its own log dir (the P2.2 shakeout lesson).

Usage:

    .venv/bin/python scripts/terminal_shakeout.py \
        --run-id trustrepair-01 docs/validation/probes/projects.txt

    --live      keep the configured reasoning provider (default: force offline)
    --db PATH   reuse a database file across probe files (default: fresh /tmp
                database per conversation, deleted first)
    --no-assert print the turn table without failing on expectation mismatches
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOG_ROOT = REPO_ROOT / "logs" / "chats"


@dataclass
class ProbeTurn:
    text: str
    checks: dict[str, str] = field(default_factory=dict)


@dataclass
class TurnResult:
    user_text: str
    response: dict
    failures: list[str] = field(default_factory=list)


def parse_probe_file(path: Path) -> list[ProbeTurn]:
    turns: list[ProbeTurn] = []
    for raw_line in path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        text, _, expectation = line.partition(" ;; ")
        checks: dict[str, str] = {}
        for token in expectation.split():
            key, _, value = token.partition("=")
            if key and value:
                checks[key] = value
        turns.append(ProbeTurn(text=text.strip(), checks=checks))
    return turns


def source_matches(expected: str, actual: str | None) -> bool:
    if expected == "server":
        return actual is None or actual == "server" or actual.startswith("server")
    if expected == "model":
        return actual is not None and actual.startswith("model:")
    if expected == "directed":
        return actual is not None and actual.startswith("directed-model:")
    if expected == "null":
        return actual is None
    return actual == expected


def field_matches(expected: str, actual: object) -> bool:
    if expected == "null":
        return actual is None
    return isinstance(actual, str) and actual.lower() == expected.lower()


def check_turn(turn: ProbeTurn, response: dict) -> list[str]:
    failures: list[str] = []
    for key, expected in turn.checks.items():
        if key == "source":
            actual = response.get("response_source")
            if not source_matches(expected, actual):
                failures.append(f"source: expected {expected}, got {actual!r}")
        elif key == "project":
            actual = response.get("current_project")
            if not field_matches(expected, actual):
                failures.append(f"project: expected {expected}, got {actual!r}")
        elif key == "needs_connect":
            actual = response.get("needs_connect")
            if not field_matches(expected, actual):
                failures.append(
                    f"needs_connect: expected {expected}, got {actual!r}"
                )
        elif key == "speech~":
            actual = response.get("speech") or ""
            if expected.lower() not in actual.lower():
                failures.append(f"speech missing {expected!r}: got {actual!r}")
        elif key == "content~":
            actual = response.get("content") or ""
            if expected.lower() not in str(actual).lower():
                failures.append(f"content missing {expected!r}")
        else:
            failures.append(f"unknown check key {key!r}")
    return failures


def run_conversation(
    probe_path: Path,
    log_dir: Path,
    db_path: Path,
    live: bool,
) -> Path:
    turns = parse_probe_file(probe_path)
    lines = [turn.text for turn in turns]
    if not any(line.strip().lower() in {"quit", "exit"} for line in lines):
        lines.append("quit")

    log_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["ASSISTANT_DB_PATH"] = str(db_path)
    env["ASSISTANT_CHAT_LOG"] = "1"
    env["ASSISTANT_CHAT_LOG_DIR"] = str(log_dir)
    env["ASSISTANT_TERMINAL_IDLE_NUDGE_SECONDS"] = "3600"
    if not live:
        # Existing environment always beats .env in load_dotenv, so blanking
        # these forces the deterministic offline provider.
        env["OLLAMA_MODEL"] = ""
        env["OPENAI_API_KEY"] = ""
        env["BLOB_DEV"] = ""

    existing_logs = set(log_dir.glob("*.jsonl"))
    subprocess.run(
        [sys.executable, "-m", "server.assistant_api"],
        input="\n".join(lines) + "\n",
        text=True,
        capture_output=True,
        cwd=REPO_ROOT,
        env=env,
        timeout=600,
        check=False,
    )
    new_logs = sorted(set(log_dir.glob("*.jsonl")) - existing_logs)
    if not new_logs:
        raise RuntimeError(f"no chat log produced in {log_dir}")
    return new_logs[-1]


def collect_turn_results(log_path: Path, turns: list[ProbeTurn]) -> list[TurnResult]:
    pending_user: str | None = None
    pairs: list[tuple[str, dict]] = []
    for line in log_path.read_text().splitlines():
        record = json.loads(line)
        if record["type"] == "user.message":
            pending_user = record["text"]
        elif record["type"] in {"assistant.response", "assistant.done"}:
            if pending_user is not None:
                pairs.append((pending_user, record["response"]))
                pending_user = None

    results: list[TurnResult] = []
    remaining = list(turns)
    for user_text, response in pairs:
        turn = next((t for t in remaining if t.text == user_text), None)
        if turn is not None:
            remaining.remove(turn)
        failures = check_turn(turn, response) if turn is not None else []
        results.append(
            TurnResult(user_text=user_text, response=response, failures=failures)
        )
    return results


def render_results(probe_path: Path, log_path: Path, results: list[TurnResult]) -> int:
    failure_count = 0
    print(f"\n=== {probe_path.name} -> {log_path}")
    for index, result in enumerate(results, start=1):
        response = result.response
        source = response.get("response_source")
        speech = (response.get("speech") or "").replace("\n", " ")
        print(
            f"{index:>2}. {result.user_text!r}\n"
            f"    source={source!r} project={response.get('current_project')!r} "
            f"needs_connect={response.get('needs_connect')!r}\n"
            f"    speech={speech[:120]!r}"
        )
        for failure in result.failures:
            failure_count += 1
            print(f"    FAIL {failure}")
    return failure_count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probes", nargs="+", type=Path)
    parser.add_argument("--run-id", default="shakeout")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--no-assert", action="store_true")
    args = parser.parse_args()

    total_failures = 0
    for probe_path in args.probes:
        convo_name = probe_path.stem
        log_dir = DEFAULT_LOG_ROOT / args.run_id / convo_name
        if args.db is not None:
            db_path = args.db
        else:
            db_path = Path(f"/tmp/blob-shakeout-{args.run_id}-{convo_name}.sqlite3")
            if db_path.exists():
                db_path.unlink()
        turns = parse_probe_file(probe_path)
        log_path = run_conversation(probe_path, log_dir, db_path, live=args.live)
        results = collect_turn_results(log_path, turns)
        total_failures += render_results(probe_path, log_path, results)

    if total_failures and not args.no_assert:
        print(f"\n{total_failures} expectation failure(s).")
        return 1
    print("\nAll expectations met." if not total_failures else "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
