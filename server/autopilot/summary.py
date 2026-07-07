from __future__ import annotations

from server.storage.repositories import AutopilotActivityRecord


def format_away_summary(records: list[AutopilotActivityRecord]) -> str:
    if not records:
        return "No autopilot activity recorded while you were away."

    ordered_records = list(reversed(records))
    noun = "task" if len(records) == 1 else "tasks"
    lines = [f"While you were away I worked on {len(records)} {noun}:"]

    for index, record in enumerate(ordered_records, start=1):
        lines.append(f"{index}. {record.task}")
        if record.reason:
            lines.append(f"   why: {record.reason}")
        if record.files_changed:
            lines.append(f"   files: {record.files_changed}")
        if record.checks_run:
            lines.append(f"   checks: {record.checks_run}")
        if record.review_result:
            lines.append(f"   review: {record.review_result}")
        if record.commit_hash:
            lines.append(f"   commit: {record.commit_hash}")
        if record.push_pr_link:
            lines.append(f"   link: {record.push_pr_link}")

    newest_record = records[0]
    if newest_record.next_planned_task:
        lines.append(f"Next planned: {newest_record.next_planned_task}")

    return "\n".join(lines)
