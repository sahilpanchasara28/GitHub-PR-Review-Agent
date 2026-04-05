"""FastAPI entry: GitHub webhooks and health checks."""

from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, Header, HTTPException, Request

from review_core.config import Settings, get_settings
from review_core.github_auth import get_installation_token
from review_core.review_orchestrator import run_pr_review
from review_core.webhook import pr_event_info, read_verified_json

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Last N delivery IDs → avoid duplicate work on GitHub retries
_MAX_DELIVERY_IDS = 2000
_recent_deliveries: OrderedDict[str, None] = OrderedDict()
_delivery_lock = asyncio.Lock()


async def _remember_delivery(delivery_id: str) -> bool:
    """Return True if new, False if duplicate."""
    async with _delivery_lock:
        if delivery_id in _recent_deliveries:
            return False
        _recent_deliveries[delivery_id] = None
        while len(_recent_deliveries) > _MAX_DELIVERY_IDS:
            _recent_deliveries.popitem(last=False)
        return True


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http = httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0))
    yield
    await app.state.http.aclose()


app = FastAPI(title="PR Review Agent", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


async def _process_pr_review(
    installation_id: int,
    owner: str,
    repo: str,
    pr_number: int,
    settings: Settings,
) -> None:
    client: httpx.AsyncClient = app.state.http
    try:
        token = await get_installation_token(client, settings, installation_id)
        await run_pr_review(client, token, owner, repo, pr_number, settings)
    except Exception:
        logger.exception(
            "Review failed for %s/%s#%s (installation %s)",
            owner,
            repo,
            pr_number,
            installation_id,
        )


@app.post("/webhook")
async def github_webhook(
    request: Request,
    x_github_event: str | None = Header(None, alias="X-GitHub-Event"),
    x_github_delivery: str | None = Header(None, alias="X-GitHub-Delivery"),
) -> dict[str, Any]:
    settings = get_settings()
    if not settings.github_webhook_secret.strip():
        raise HTTPException(status_code=503, detail="GITHUB_WEBHOOK_SECRET is not configured")
    if not settings.github_app_id.strip() or not (
        settings.github_private_key.strip() or settings.github_private_key_path.strip()
    ):
        raise HTTPException(
            status_code=503,
            detail="GitHub App credentials are not configured (APP_ID and private key)",
        )
    payload = await read_verified_json(request, settings.github_webhook_secret)

    if x_github_event == "ping":
        return {"ok": True, "msg": "pong"}

    if x_github_event != "pull_request":
        return {"ok": True, "ignored": True, "event": x_github_event}

    info = pr_event_info(payload)
    if not info:
        return {"ok": True, "ignored": True, "reason": "action not handled"}

    installation_id, owner, repo, pr_number = info

    delivery = x_github_delivery or ""
    if delivery and not await _remember_delivery(delivery):
        return {"ok": True, "duplicate": True}

    asyncio.create_task(
        _process_pr_review(installation_id, owner, repo, pr_number, settings)
    )
    return {"ok": True, "queued": True, "repo": f"{owner}/{repo}", "pr": pr_number}
