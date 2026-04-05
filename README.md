# PR Review Agent

FastAPI service that reacts to GitHub `pull_request` webhooks, runs optional Semgrep/Bandit, loads team conventions from the default branch, asks **Google Gemini** for a structured review, and posts a **PR review** on GitHub. The same logic is exposed as an **MCP** stdio server for local use in Cursor or other MCP clients.

## Stack

- Python 3.12+, FastAPI, httpx, PyJWT, `google-genai`, MCP (`mcp` + FastMCP)

## Quick start (local)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# fill .env — for webhook mode you need a GitHub App + Gemini key
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Health check: `GET /health`  
Webhook: `POST /webhook` (GitHub sends `X-Hub-Signature-256`)

## GitHub App setup

1. Create a [GitHub App](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app) for your account or organization.
2. **Webhook URL**: `https://<your-host>/webhook`  
   **Secret**: generate a strong secret; set `GITHUB_WEBHOOK_SECRET` to the same value.
3. **Permissions**
   - Repository: **Contents** — Read-only  
   - Repository: **Metadata** — Read-only  
   - Repository: **Pull requests** — Read and write  
4. **Subscribe to events**: Pull request  
5. Generate and download a **private key** (PEM). Set `GITHUB_PRIVATE_KEY` to the PEM text (escape newlines as `\n`) or set `GITHUB_PRIVATE_KEY_PATH`.
6. Note the **App ID** → `GITHUB_APP_ID`.

## Environment variables

| Variable | Purpose |
|----------|---------|
| `GITHUB_APP_ID` | App ID (webhook / installation token flow) |
| `GITHUB_WEBHOOK_SECRET` | Webhook HMAC secret |
| `GITHUB_PRIVATE_KEY` or `GITHUB_PRIVATE_KEY_PATH` | App private key PEM |
| `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com/apikey) key |
| `GEMINI_MODEL` | Model id (default `gemini-2.5-flash-lite`) |
| `GITHUB_TOKEN` | PAT with `repo` scope — **only for MCP tools**, not for production webhook |

Convention files are read from the repo **default branch** (allowlist in `review_core/conventions.py`).

## License

MIT (add a `LICENSE` file if you publish the project).
