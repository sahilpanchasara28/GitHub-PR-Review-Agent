"""GitHub REST helpers for PR review flow."""

from __future__ import annotations

from typing import Any

import httpx

GITHUB_ACCEPT = "application/vnd.github+json"
GITHUB_API_VERSION = "2022-11-28"


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": GITHUB_ACCEPT,
        "X-GitHub-Api-Version": GITHUB_API_VERSION,
    }


async def get_pull_request(
    client: httpx.AsyncClient,
    token: str,
    owner: str,
    repo: str,
    pull_number: int,
) -> dict[str, Any]:
    url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pull_number}"
    r = await client.get(url, headers=_headers(token))
    r.raise_for_status()
    return r.json()


async def list_pr_files(
    client: httpx.AsyncClient,
    token: str,
    owner: str,
    repo: str,
    pull_number: int,
) -> list[dict[str, Any]]:
    url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pull_number}/files"
    files: list[dict[str, Any]] = []
    page = 1
    while True:
        r = await client.get(
            url,
            headers=_headers(token),
            params={"per_page": 100, "page": page},
        )
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        files.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return files


async def get_file_content(
    client: httpx.AsyncClient,
    token: str,
    owner: str,
    repo: str,
    path: str,
    ref: str,
) -> str | None:
    from urllib.parse import quote

    enc = quote(path, safe="")
    url = f"https://api.github.com/repos/{owner}/{repo}/contents/{enc}"
    r = await client.get(url, headers=_headers(token), params={"ref": ref})
    if r.status_code == 404:
        return None
    r.raise_for_status()
    data = r.json()
    if isinstance(data, list):
        return None
    import base64

    if data.get("encoding") == "base64" and data.get("content"):
        raw = base64.b64decode(data["content"].replace("\n", ""))
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return None
    return None


async def get_repo(
    client: httpx.AsyncClient,
    token: str,
    owner: str,
    repo: str,
) -> dict[str, Any]:
    url = f"https://api.github.com/repos/{owner}/{repo}"
    r = await client.get(url, headers=_headers(token))
    r.raise_for_status()
    return r.json()


async def list_repo_path(
    client: httpx.AsyncClient,
    token: str,
    owner: str,
    repo: str,
    path: str,
    ref: str,
) -> list[dict[str, Any]] | None:
    """Return directory listing JSON list, or None if missing/not a directory."""
    from urllib.parse import quote

    enc = quote(path.strip("/"), safe="/")
    url = f"https://api.github.com/repos/{owner}/{repo}/contents/{enc}"
    r = await client.get(url, headers=_headers(token), params={"ref": ref})
    if r.status_code == 404:
        return None
    r.raise_for_status()
    data = r.json()
    if isinstance(data, list):
        return data
    return None


async def create_pull_request_review(
    client: httpx.AsyncClient,
    token: str,
    owner: str,
    repo: str,
    pull_number: int,
    *,
    commit_id: str,
    body: str,
    event: str = "COMMENT",
    comments: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pull_number}/reviews"
    payload: dict[str, Any] = {
        "commit_id": commit_id,
        "body": body,
        "event": event,
    }
    if comments:
        payload["comments"] = comments
    r = await client.post(url, headers=_headers(token), json=payload)
    r.raise_for_status()
    return r.json()
