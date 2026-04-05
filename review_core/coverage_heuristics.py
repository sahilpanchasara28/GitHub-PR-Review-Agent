"""Heuristics for likely missing tests based on changed paths."""

from __future__ import annotations

from review_core.config import Settings


def _prefixes(csv: str) -> list[str]:
    return [p.strip().rstrip("/") + "/" for p in csv.split(",") if p.strip()]


def analyze_test_coverage_signal(
    changed_files: list[str],
    settings: Settings,
) -> str:
    """
    If production paths changed but no test paths changed, return a short note for the LLM.
    """
    src_roots = _prefixes(settings.src_glob_hints)
    test_roots = _prefixes(settings.test_glob_hints)

    def is_under(path: str, roots: list[str]) -> bool:
        path_n = path.replace("\\", "/")
        return any(path_n.startswith(r) or f"/{r}" in path_n for r in roots)

    src_touched = any(is_under(f, src_roots) for f in changed_files)
    test_touched = any(is_under(f, test_roots) for f in changed_files)

    if not changed_files:
        return ""
    if src_touched and not test_touched:
        return (
            "Heuristic: changes touch likely production paths "
            f"({settings.src_glob_hints}) but no files under test roots "
            f"({settings.test_glob_hints}) were modified. Flag if new behavior "
            "lacks tests."
        )
    if src_touched and test_touched:
        return (
            "Heuristic: both production and test paths were modified in this PR "
            "(based on configured prefixes)."
        )
    return (
        "Heuristic: changed files do not match configured production prefixes; "
        "skip strict test-gap signaling."
    )
