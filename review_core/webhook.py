"""Verify GitHub webhook signatures and parse payloads."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

from fastapi import HTTPException, Request


def verify_github_signature(body: bytes, secret: str, signature_header: str | None) -> None:
    if not signature_header or not signature_header.startswith("sha256="):
        raise HTTPException(status_code=401, detail="Missing or invalid signature")
    mac = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    expected = signature_header.removeprefix("sha256=")
    if not hmac.compare_digest(mac, expected):
        raise HTTPException(status_code=401, detail="Invalid signature")


async def read_verified_json(request: Request, secret: str) -> dict[str, Any]:
    body = await request.body()
    sig = request.headers.get("X-Hub-Signature-256")
    verify_github_signature(body, secret, sig)
    try:
        return json.loads(body.decode("utf-8"))
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail="Invalid JSON") from e


def pr_event_info(payload: dict[str, Any]) -> tuple[int, str, str, int] | None:
    """
    If this is a pull_request event we handle, return
    (installation_id, owner, repo, pr_number).
    """
    if payload.get("action") not in ("opened", "synchronize", "reopened"):
        return None
    installation = payload.get("installation") or {}
    inst_id = installation.get("id")
    if inst_id is None:
        return None
    repo = payload.get("repository") or {}
    full_name = repo.get("full_name")
    if not full_name or "/" not in full_name:
        return None
    owner, name = full_name.split("/", 1)
    pr = payload.get("pull_request") or {}
    num = pr.get("number")
    if num is None:
        return None
    return int(inst_id), owner, name, int(num)
