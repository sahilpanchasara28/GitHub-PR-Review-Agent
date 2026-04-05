"""MCP tools: PR context, conventions, static checks, and full review (uses GITHUB_TOKEN)."""

from __future__ import annotations

import httpx
from mcp.server.fastmcp import FastMCP

from review_core.config import get_settings
from review_core.conventions import fetch_conventions_bundle
from review_core.github_client import get_pull_request, list_pr_files
from review_core.review_orchestrator import run_pr_review
from review_core.static_analysis import run_static_checks

mcp = FastMCP("github-pr-review-agent")


def _require_pat() -> str:
    settings = get_settings()
    token = settings.github_token.strip()
    if not token:
        raise ValueError(
            "GITHUB_TOKEN is required for MCP tools (Personal Access Token with repo scope)."
        )
    return token


@mcp.tool()
async def get_pr_diff(owner: str, repo: str, pull_number: int) -> str:
    """Fetch PR title, metadata, and per-file patches from GitHub."""
    token = _require_pat()
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as client:
        pr = await get_pull_request(client, token, owner, repo, pull_number)
        files = await list_pr_files(client, token, owner, repo, pull_number)
    lines = [
        f"Title: {pr.get('title')}",
        f"State: {pr.get('state')} merged: {pr.get('merged')}",
        f"URL: {pr.get('html_url')}",
        "",
        "## Files",
    ]
    for f in files:
        patch = f.get("patch") or "(no patch — binary or too large)"
        if len(patch) > 15000:
            patch = patch[:15000] + "\n... truncated"
        lines.append(f"### {f.get('filename')} ({f.get('status')})\n```diff\n{patch}\n```\n")
    return "\n".join(lines)


@mcp.tool()
async def get_conventions_context(owner: str, repo: str) -> str:
    """Load allowlisted convention files from the repo default branch."""
    token = _require_pat()
    settings = get_settings()
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as client:
        return await fetch_conventions_bundle(client, token, owner, repo, settings)


@mcp.tool()
async def run_static_checks_on_text(files_json: str) -> str:
    """
    Run Semgrep/Bandit on a JSON object mapping repo-relative paths to file contents, e.g.
    '{"src/a.py": "def f(): pass"}'
    """
    import json

    try:
        data = json.loads(files_json)
    except json.JSONDecodeError as e:
        return f"Invalid JSON: {e}"
    if not isinstance(data, dict):
        return "Expected a JSON object of path -> content strings."
    files = {str(k): str(v) for k, v in data.items()}
    settings = get_settings()
    return await run_static_checks(files, settings) or "(no findings or tools missing)"


@mcp.tool()
async def review_pr(owner: str, repo: str, pull_number: int) -> str:
    """Run full review and post to GitHub (needs GITHUB_TOKEN and GEMINI_API_KEY)."""
    token = _require_pat()
    settings = get_settings()
    async with httpx.AsyncClient(timeout=httpx.Timeout(300.0)) as client:
        result = await run_pr_review(client, token, owner, repo, pull_number, settings)
    rid = (result.get("review") or {}).get("id")
    return f"Posted review id={rid} to {owner}/{repo}#{pull_number}"


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
