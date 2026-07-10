from __future__ import annotations

import base64
import json
import re
import uuid
from dataclasses import dataclass, field
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .services import (
    ActionParameter,
    ServiceAction,
    ServiceRequest,
    ServiceResult,
    ServiceResultStatus,
)

GITHUB_API_URL = "https://api.github.com"

GITHUB_ACTIONS: tuple[ServiceAction, ...] = (
    ServiceAction(
        name="read_repo",
        description="Read repository metadata and the default branch.",
        requires_approval=False,
        risk_level="read",
        policy_status="allowed",
        parameters=(
            ActionParameter(
                name="repo",
                type="string",
                required=True,
                description='Repository in "owner/name" form.',
            ),
        ),
    ),
    ServiceAction(
        name="open_pr",
        description=(
            "Create a branch, commit proposed file changes, and open a pull "
            "request."
        ),
        requires_approval=True,
        risk_level="write",
        policy_status="allowed",
        parameters=(
            ActionParameter(
                name="repo",
                type="string",
                required=True,
                description='Repository in "owner/name" form.',
            ),
            ActionParameter(
                name="title",
                type="string",
                required=True,
                description="Pull request title and commit message basis.",
            ),
            ActionParameter(
                name="files",
                type="object",
                required=True,
                description="Map of repository-relative file paths to full contents.",
            ),
            ActionParameter(
                name="body",
                type="string",
                required=False,
                description="Optional pull request description.",
            ),
            ActionParameter(
                name="base",
                type="string",
                required=False,
                description="Optional base branch; defaults to the repository default.",
            ),
            ActionParameter(
                name="branch",
                type="string",
                required=False,
                description="Optional new branch name.",
            ),
        ),
    ),
)


@dataclass(frozen=True)
class GitHubConnector:
    name: str = "github"
    actions: tuple[ServiceAction, ...] = field(default_factory=lambda: GITHUB_ACTIONS)

    def run(self, request: ServiceRequest) -> ServiceResult:
        # Credentials are injected by the runtime from encrypted storage,
        # never read from user input or env vars.
        token = request.credentials.get("key", "").strip()
        if not token:
            return ServiceResult(
                summary=(
                    "GitHub is not configured. Connect GitHub with a personal "
                    "access token before Blob can touch a repository."
                ),
                data={"configured": False},
                status=ServiceResultStatus.NEEDS_CONFIG,
            )

        if request.action_name == "read_repo":
            return _read_repo(request, token)

        if request.action_name == "open_pr":
            return _open_pr(request, token)

        return ServiceResult(
            summary=f"Unknown GitHub action: {request.action_name}.",
            data={"error": True},
            status=ServiceResultStatus.UNSUPPORTED_ACTION,
        )


def _read_repo(request: ServiceRequest, token: str) -> ServiceResult:
    repo = _repo_parameter(request)
    if repo is None:
        return ServiceResult(
            summary='GitHub read_repo needs a repository like "owner/name".',
            data={"error": True},
            status=ServiceResultStatus.MISSING_INPUT,
        )

    try:
        payload = _github_json("GET", f"/repos/{repo}", token)
    except RuntimeError as error:
        return _failed(f"GitHub read_repo failed: {error}")

    return ServiceResult(
        summary=(
            f"{payload.get('full_name', repo)} — default branch "
            f"{payload.get('default_branch', '?')}."
        ),
        data={
            "repo": payload.get("full_name", repo),
            "default_branch": payload.get("default_branch", ""),
            "description": payload.get("description") or "",
            "private": bool(payload.get("private", False)),
        },
    )


def _open_pr(request: ServiceRequest, token: str) -> ServiceResult:
    repo = _repo_parameter(request)
    title = str(request.parameters.get("title") or "").strip()
    files = _files_parameter(request)
    body = str(request.parameters.get("body") or "").strip()
    if repo is None or not title or not files:
        missing = []
        if repo is None:
            missing.append('a repository like "owner/name"')
        if not title:
            missing.append("a pull request title")
        if not files:
            missing.append("at least one proposed file change")
        return ServiceResult(
            summary=f"GitHub open_pr needs {', '.join(missing)}.",
            data={"error": True},
            status=ServiceResultStatus.MISSING_INPUT,
        )

    try:
        repo_info = _github_json("GET", f"/repos/{repo}", token)
        base = str(request.parameters.get("base") or "").strip() or str(
            repo_info.get("default_branch") or "main"
        )
        base_ref = _github_json("GET", f"/repos/{repo}/git/ref/heads/{base}", token)
        base_sha = str(base_ref.get("object", {}).get("sha", ""))
        if not base_sha:
            return _failed(f"GitHub open_pr: no sha found for base branch {base}.")

        branch = str(request.parameters.get("branch") or "").strip() or _branch_name(
            title
        )
        _github_json(
            "POST",
            f"/repos/{repo}/git/refs",
            token,
            {"ref": f"refs/heads/{branch}", "sha": base_sha},
        )

        for path, content in files.items():
            _commit_file(repo, branch, path, content, title, token)

        pull = _github_json(
            "POST",
            f"/repos/{repo}/pulls",
            token,
            {"title": title, "head": branch, "base": base, "body": body},
        )
    except RuntimeError as error:
        return _failed(f"GitHub open_pr failed: {error}")

    number = pull.get("number", "?")
    return ServiceResult(
        summary=f"Opened pull request #{number}: {title}",
        data={
            "url": pull.get("html_url", ""),
            "number": number,
            "repo": repo,
            "branch": branch,
            "base": base,
            "files": sorted(files),
        },
    )


def _commit_file(
    repo: str,
    branch: str,
    path: str,
    content: str,
    title: str,
    token: str,
) -> None:
    # The contents API needs the current blob sha to update an existing file;
    # a missing file (404) means this is a create.
    payload: dict[str, object] = {
        "message": f"{title} ({path})",
        "content": base64.b64encode(content.encode()).decode(),
        "branch": branch,
    }
    try:
        existing = _github_json(
            "GET", f"/repos/{repo}/contents/{path}?ref={branch}", token
        )
        if isinstance(existing, dict) and existing.get("sha"):
            payload["sha"] = existing["sha"]
    except RuntimeError as error:
        if "404" not in str(error):
            raise

    _github_json("PUT", f"/repos/{repo}/contents/{path}", token, payload)


def _repo_parameter(request: ServiceRequest) -> str | None:
    repo = str(request.parameters.get("repo") or "").strip().strip("/")
    if re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        return repo

    return None


def _files_parameter(request: ServiceRequest) -> dict[str, str]:
    raw = request.parameters.get("files")
    if isinstance(raw, dict):
        return {
            str(path).strip(): str(content)
            for path, content in raw.items()
            if str(path).strip()
        }

    return {}


def _branch_name(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].strip("-")
    return f"blob/{slug or 'change'}-{uuid.uuid4().hex[:6]}"


def _failed(summary: str) -> ServiceResult:
    return ServiceResult(
        summary=summary,
        data={"error": True},
        status=ServiceResultStatus.FAILED,
    )


def _github_json(
    method: str,
    path: str,
    token: str,
    payload: dict[str, object] | None = None,
) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    request = Request(
        f"{GITHUB_API_URL}{path}",
        data=data,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "blob-assistant",
            "Content-Type": "application/json",
        },
        method=method,
    )
    try:
        with urlopen(request, timeout=30) as response:
            body = response.read()
            return json.loads(body) if body else {}
    except HTTPError as error:
        detail = error.read().decode(errors="replace")
        raise RuntimeError(f"GitHub HTTP {error.code}: {detail[:200]}") from error
    except URLError as error:
        raise RuntimeError(f"GitHub network error: {error.reason}") from error
