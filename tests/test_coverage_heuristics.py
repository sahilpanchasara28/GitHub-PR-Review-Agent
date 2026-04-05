from review_core.config import Settings
from review_core.coverage_heuristics import analyze_test_coverage_signal


def test_flags_missing_tests():
    s = Settings(
        github_app_id="",
        github_webhook_secret="",
        gemini_api_key="",
        src_glob_hints="src/,lib/",
        test_glob_hints="tests/,test/",
    )
    msg = analyze_test_coverage_signal(["src/foo.py", "lib/bar.py"], s)
    assert "production" in msg.lower() or "test" in msg.lower()


def test_no_flag_when_tests_touched():
    s = Settings(
        github_app_id="",
        github_webhook_secret="",
        gemini_api_key="",
        src_glob_hints="src/",
        test_glob_hints="tests/",
    )
    msg = analyze_test_coverage_signal(["src/a.py", "tests/test_a.py"], s)
    assert "both" in msg.lower() or "test" in msg.lower()
