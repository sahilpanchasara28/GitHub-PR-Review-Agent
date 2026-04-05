from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    github_app_id: str = Field(
        default="",
        description="GitHub App numeric ID (required for /webhook, not for MCP-only)",
    )
    github_webhook_secret: str = Field(
        default="",
        description="Webhook HMAC secret (required for /webhook)",
    )
    github_private_key: str = Field(
        default="",
        description="PEM private key (use \\n for newlines) or leave empty if using path",
    )
    github_private_key_path: str = Field(
        default="",
        description="Path to PEM file if github_private_key is not set",
    )

    gemini_api_key: str = Field(default="", description="Google AI Studio / Gemini API key")
    gemini_model: str = Field(default="gemini-2.0-flash", description="Gemini model id")

    # Optional: PAT for MCP tools when not using installation token flow
    github_token: str = Field(
        default="",
        description="PAT for MCP (repo scope). Webhooks use installation tokens instead.",
    )

    conventions_max_bytes: int = Field(default=120_000, ge=1024)
    pr_context_max_files: int = Field(default=40, ge=1)
    pr_file_max_bytes: int = Field(default=64_000, ge=1024)

    src_glob_hints: str = Field(
        default="src/,lib/,app/,pkg/",
        description="Comma-separated path prefixes treated as production code for test heuristics",
    )
    test_glob_hints: str = Field(
        default="tests/,test/,__tests__/",
        description="Comma-separated path prefixes treated as test roots",
    )

    semgrep_enabled: bool = Field(default=True)
    bandit_enabled: bool = Field(default=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
