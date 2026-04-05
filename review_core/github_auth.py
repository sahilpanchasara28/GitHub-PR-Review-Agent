"""GitHub App JWT and installation access tokens."""

from __future__ import annotations

import time

import httpx
import jwt

from review_core.config import Settings


def _load_private_key_pem(settings: Settings) -> str:
    if settings.github_private_key.strip():
        return settings.github_private_key.replace("\\n", "\n").strip()
    if settings.github_private_key_path.strip():
        with open(settings.github_private_key_path, encoding="utf-8") as f:
            return f.read()
    raise ValueError("Set GITHUB_PRIVATE_KEY or GITHUB_PRIVATE_KEY_PATH")


def create_app_jwt(settings: Settings) -> str:
    now = int(time.time())
    pem = _load_private_key_pem(settings)
    payload = {
        "iat": now - 60,
        "exp": now + 600,
        "iss": settings.github_app_id,
    }
    return jwt.encode(payload, pem, algorithm="RS256")


async def get_installation_token(
    client: httpx.AsyncClient,
    settings: Settings,
    installation_id: int,
) -> str:
    """Return a short-lived installation access token."""
    app_jwt = create_app_jwt(settings)
    url = f"https://api.github.com/app/installations/{installation_id}/access_tokens"
    r = await client.post(
        url,
        headers={
            "Authorization": f"Bearer {app_jwt}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    r.raise_for_status()
    data = r.json()
    return str(data["token"])
