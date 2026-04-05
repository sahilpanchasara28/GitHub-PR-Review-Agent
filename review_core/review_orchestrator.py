"""End-to-end PR review: context → static checks → Gemini → GitHub review."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from review_core.config import Settings
from review_core.conventions import fetch_conventions_bundle
from review_core.coverage_heuristics import analyze_test_coverage_signal
from review_core.github_client import (
    create_pull_request_review,
    get_file_content,
    get_pull_request,
    list_pr_files,
)
from review_core.llm_review import format_review_markdown, generate_review
from review_core.static_analysis import run_static_checks

logger = logging.getLogger(__name__)


def _build_user_prompt(
    *,
    owner: str,
    repo: str,
    pr: dict[str, Any],
    files: list[dict[str, Any]],
    file_excerpts: dict[str, str],
    conventions: str,
    static_block: str,
    coverage_note: str,
) -> str:
    title = pr.get("title", "")
    body = pr.get("body") or ""
    user = (pr.get("user") or {}).get("login", "")
    head = (pr.get("head") or {}).get("sha", "")
    base = (pr.get("base") or {}).get("ref", "")

    file_lines = []
    for f in files:
        status = f.get("status")
        filename = f.get("filename")
        patch = f.get("patch") or ""
        if patch and len(patch) > 12000:
            patch = patch[:12000] + "\n... (truncated)"
        file_lines.append(f"### {filename} ({status})\n\n```diff\n{patch}\n```\n")

    excerpts = []
    for path, content in sorted(file_excerpts.items()):
        excerpts.append(f"#### Full excerpt: `{path}`\n\n```\n{content}\n```\n")

    return f"""Repository: {owner}/{repo}
PR title: {title}
Author: @{user}
Base: {base}  Head: {head}

## PR description
{body}

## Changed files (patches from GitHub)
{"".join(file_lines)}

## Selected full file excerpts (head ref)
{"".join(excerpts) if excerpts else "(none — large or binary files omitted)"}

## Team conventions (default branch)
{conventions}

## Static analysis
{static_block or "(no Semgrep/Bandit output — binaries not installed or no issues)"}

## Test coverage heuristic
{coverage_note}
"""


async def run_pr_review(
    client: httpx.AsyncClient,
    token: str,
    owner: str,
    repo: str,
    pull_number: int,
    settings: Settings,
) -> dict[str, Any]:
    pr = await get_pull_request(client, token, owner, repo, pull_number)
    files = await list_pr_files(client, token, owner, repo, pull_number)
    head_sha = str((pr.get("head") or {}).get("sha") or "")

    changed_paths = [str(f.get("filename", "")) for f in files if f.get("filename")]
    coverage_note = analyze_test_coverage_signal(changed_paths, settings)

    conventions = await fetch_conventions_bundle(client, token, owner, repo, settings)

    # Cap files for full content fetch
    max_files = settings.pr_context_max_files
    max_bytes = settings.pr_file_max_bytes
    file_excerpts: dict[str, str] = {}
    static_snapshot: dict[str, str] = {}

    for fmeta in files[:max_files]:
        path = str(fmeta.get("filename", ""))
        if not path or fmeta.get("status") == "removed":
            continue
        raw = await get_file_content(client, token, owner, repo, path, head_sha)
        if raw is None:
            continue
        if len(raw.encode("utf-8")) <= max_bytes:
            file_excerpts[path] = raw
        static_snapshot[path] = raw if len(raw) <= max_bytes else raw[:max_bytes]

    static_block = await run_static_checks(static_snapshot, settings)

    user_prompt = _build_user_prompt(
        owner=owner,
        repo=repo,
        pr=pr,
        files=files,
        file_excerpts=file_excerpts,
        conventions=conventions,
        static_block=static_block,
        coverage_note=coverage_note,
    )

    review = await generate_review(user_prompt, settings)
    body_md = format_review_markdown(review)

    changed_set = set(changed_paths)
    gh_comments: list[dict[str, Any]] = []
    for item in review.get("inline") or []:
        path = item.get("path")
        if path not in changed_set:
            continue
        gh_comments.append(
            {
                "path": path,
                "line": item["line"],
                "side": "RIGHT",
                "body": item["body"],
            }
        )

    result = await create_pull_request_review(
        client,
        token,
        owner,
        repo,
        pull_number,
        commit_id=head_sha,
        body=body_md,
        event="COMMENT",
        comments=gh_comments or None,
    )
    logger.info("Posted review id=%s for %s/%s#%s", result.get("id"), owner, repo, pull_number)
    return {"review": result, "parsed": review}
