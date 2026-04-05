"""Fetch allowlisted convention files from the repository default branch."""

from __future__ import annotations

import httpx

from review_core.config import Settings
from review_core.github_client import get_file_content, get_repo, list_repo_path

# Single-file paths on the default branch
CONVENTION_FILE_PATHS: tuple[str, ...] = (
    ".github/CODEOWNERS",
    "CONTRIBUTING.md",
    "AGENTS.md",
    "ruff.toml",
    "pyproject.toml",
    ".prettierrc",
    ".prettierrc.json",
    ".eslintrc.json",
    ".eslintrc.cjs",
    "eslint.config.js",
    "eslint.config.mjs",
)


async def fetch_conventions_bundle(
    client: httpx.AsyncClient,
    token: str,
    owner: str,
    repo: str,
    settings: Settings,
) -> str:
    repo_meta = await get_repo(client, token, owner, repo)
    default_branch = str(repo_meta.get("default_branch") or "main")
    parts: list[str] = []
    used = 0
    max_b = settings.conventions_max_bytes

    async def append_section(title: str, path: str, text: str | None) -> None:
        nonlocal used
        if not text:
            return
        chunk = f"### {title}: `{path}`\n\n```\n{text}\n```\n\n"
        if used + len(chunk.encode("utf-8")) > max_b:
            return
        parts.append(chunk)
        used += len(chunk.encode("utf-8"))

    for path in CONVENTION_FILE_PATHS:
        content = await get_file_content(client, token, owner, repo, path, default_branch)
        await append_section("Convention file", path, content)

    rules_dir = await list_repo_path(
        client, token, owner, repo, ".cursor/rules", default_branch
    )
    if rules_dir:
        for item in rules_dir:
            if item.get("type") != "file":
                continue
            name = str(item.get("name", ""))
            if not (name.endswith(".md") or name.endswith(".mdc")):
                continue
            path = f".cursor/rules/{name}"
            content = await get_file_content(client, token, owner, repo, path, default_branch)
            await append_section("Cursor rule", path, content)

    if not parts:
        return "(No convention files found on default branch; none of the allowlisted paths exist.)"
    return "\n".join(parts)
