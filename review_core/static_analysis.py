"""Optional Semgrep and Bandit runners over PR file snapshots."""

from __future__ import annotations

import asyncio
import json
import shutil
import tempfile
from pathlib import Path

from review_core.config import Settings


async def _run_cmd(*args: str, cwd: Path | None = None) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        *args,
        cwd=cwd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out_b, err_b = await proc.communicate()
    return proc.returncode, out_b.decode(errors="replace"), err_b.decode(errors="replace")


async def run_static_checks(
    files: dict[str, str],
    settings: Settings,
) -> str:
    """
    Run semgrep (snapshot) and bandit (per Python file).
    `files` maps repo-relative path to utf-8 content. Returns text for the LLM prompt.
    """
    if not files:
        return ""

    blocks: list[str] = []

    with tempfile.TemporaryDirectory(prefix="pr_review_") as tmp:
        root = Path(tmp)
        for rel, content in files.items():
            safe = rel.strip().lstrip("/").replace("..", "_")
            path = root / safe
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

        if settings.semgrep_enabled and shutil.which("semgrep"):
            code, out, err = await _run_cmd(
                "semgrep",
                "--config",
                "auto",
                "--quiet",
                "--no-rewrite-rule-ids",
                "--json",
                str(root),
            )
            # Semgrep exits 1 when findings exist; still parse JSON.
            if code in (0, 1) and out.strip():
                try:
                    data = json.loads(out)
                    results = data.get("results") or []
                    lines = []
                    for r in results[:80]:
                        p = r.get("path", "")
                        check = r.get("check_id", "")
                        msg = (r.get("extra") or {}).get("message", "")
                        sev = (r.get("extra") or {}).get("severity", "")
                        start = (r.get("start") or {}).get("line")
                        lines.append(f"- {p}:{start} [{sev}] {check}: {msg}")
                    if lines:
                        blocks.append("## Semgrep (auto config)\n" + "\n".join(lines))
                except json.JSONDecodeError:
                    blocks.append("## Semgrep\n(parse error; raw truncated)\n" + out[:4000])
            elif err:
                blocks.append(f"## Semgrep\n(stderr): {err[:2000]}")

        if settings.bandit_enabled and shutil.which("bandit"):
            py_files = [str(p) for p in root.rglob("*.py") if p.is_file()]
            bandit_lines: list[str] = []
            for py in py_files[:30]:
                code, out, _err = await _run_cmd(
                    "bandit",
                    "-f",
                    "json",
                    "-q",
                    py,
                )
                # Bandit exits 1 when it reports issues.
                if code not in (0, 1) or not out.strip():
                    continue
                try:
                    data = json.loads(out)
                    for item in (data.get("results") or [])[:20]:
                        bandit_lines.append(
                            f"- {item.get('filename')}:{item.get('line_number')} "
                            f"[{item.get('issue_severity')}] {item.get('test_id')}: "
                            f"{item.get('issue_text')}"
                        )
                except json.JSONDecodeError:
                    continue
            if bandit_lines:
                blocks.append("## Bandit\n" + "\n".join(bandit_lines[:80]))

    return "\n\n".join(blocks) if blocks else ""
