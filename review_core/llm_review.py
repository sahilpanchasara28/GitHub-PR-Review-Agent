"""Gemini-powered structured PR review."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from google import genai
from google.genai import types

from review_core.config import Settings

SYSTEM_PROMPT = """You are a senior code reviewer. You receive PR context: diffs, excerpts, \
static analysis, conventions, and test heuristics.

Respond with a single JSON object only (no markdown fences), using this exact shape:
{
  "summary": "2-4 sentence overview",
  "sections": {
    "security": "paragraph or bullet text",
    "correctness": "paragraph or bullet text",
    "tests": "paragraph or bullet text",
    "conventions": "paragraph or bullet text",
    "nitpicks": "paragraph or bullet text"
  },
  "inline": [
    {"path": "repo-relative/path.py", "line": 12, "body": "short comment"}
  ]
}

Rules:
- Base findings on the provided material; if uncertain, say so in the section text.
- Prefer at most 8 inline comments; only use paths that appear in the changed files list.
- Use integer line numbers for the new version of the file (post-change), when possible.
- Escape strings properly for JSON.
"""


def _extract_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    fence = re.match(r"^```(?:json)?\s*([\s\S]*?)```\s*$", text, re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("No JSON object in model output")
    return json.loads(text[start : end + 1])


def _normalize_review(data: dict[str, Any]) -> dict[str, Any]:
    summary = str(data.get("summary") or "").strip()
    sections = data.get("sections") or {}
    if not isinstance(sections, dict):
        sections = {}
    inline = data.get("inline") or []
    if not isinstance(inline, list):
        inline = []
    cleaned = []
    for item in inline:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path", "")).strip()
        line = item.get("line")
        body = str(item.get("body", "")).strip()
        if not path or not body:
            continue
        try:
            ln = int(line)
        except (TypeError, ValueError):
            continue
        if ln < 1:
            continue
        cleaned.append({"path": path, "line": ln, "body": body[:65536]})
    return {
        "summary": summary,
        "sections": {str(k): str(v) for k, v in sections.items()},
        "inline": cleaned[:12],
    }


def generate_review_sync(
    user_prompt: str,
    settings: Settings,
) -> dict[str, Any]:
    if not settings.gemini_api_key.strip():
        raise ValueError("GEMINI_API_KEY is required")
    client = genai.Client(api_key=settings.gemini_api_key)
    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=0.2,
            max_output_tokens=8192,
        ),
    )
    text = response.text or ""
    parsed = _extract_json_object(text)
    return _normalize_review(parsed)


async def generate_review(user_prompt: str, settings: Settings) -> dict[str, Any]:
    return await asyncio.to_thread(generate_review_sync, user_prompt, settings)


def format_review_markdown(review: dict[str, Any]) -> str:
    lines: list[str] = []
    if review.get("summary"):
        lines.append("## Summary")
        lines.append(review["summary"])
        lines.append("")
    sections = review.get("sections") or {}
    order = ["security", "correctness", "tests", "conventions", "nitpicks"]
    titles = {
        "security": "Security",
        "correctness": "Correctness",
        "tests": "Tests & coverage",
        "conventions": "Conventions",
        "nitpicks": "Nitpicks",
    }
    for key in order:
        body = sections.get(key)
        if body:
            lines.append(f"## {titles.get(key, key.title())}")
            lines.append(body)
            lines.append("")
    lines.append("---\n*Automated review by PR Review Agent (Gemini).*")
    return "\n".join(lines).strip()
