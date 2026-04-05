import hashlib
import hmac

import pytest
from fastapi import HTTPException

from review_core.webhook import pr_event_info, verify_github_signature


def test_verify_github_signature_ok():
    body = b'{"action":"opened"}'
    secret = "testsecret"
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    verify_github_signature(body, secret, sig)


def test_verify_github_signature_bad():
    body = b"{}"
    secret = "a"
    with pytest.raises(HTTPException):
        verify_github_signature(body, secret, "sha256=deadbeef")


def test_pr_event_info_opened():
    payload = {
        "action": "opened",
        "installation": {"id": 12345},
        "repository": {"full_name": "acme/widget"},
        "pull_request": {"number": 7},
    }
    assert pr_event_info(payload) == (12345, "acme", "widget", 7)


def test_pr_event_info_ignored_action():
    payload = {"action": "labeled", "installation": {"id": 1}, "repository": {"full_name": "a/b"}}
    assert pr_event_info(payload) is None
