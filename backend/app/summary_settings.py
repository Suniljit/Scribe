import json
import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.config import DATA_DIR, LOCAL_SUMMARY_MODEL

Provider = Literal["local", "openai", "anthropic", "openrouter"]

DEFAULT_MODELS: dict[Provider, str] = {
    "local": LOCAL_SUMMARY_MODEL,
    "openai": "gpt-6.2-sol",
    "anthropic": "claude-opus-5-6",
    "openrouter": "anthropic/claude-opus-5.6",
}
_KEY_ENV: dict[Provider, str] = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}


class SummarySettings(BaseModel):
    provider: Provider = "local"
    # Summarize as soon as a transcript is ready.
    auto: bool = True
    # The template automatic summaries use.
    template_id: str = "general"
    models: dict[Provider, str] = {}
    api_keys: dict[Provider, str] = {}

    def model_for(self, provider: Provider) -> str:
        return self.models.get(provider) or DEFAULT_MODELS[provider]

    def key_for(self, provider: Provider) -> str | None:
        env = _KEY_ENV.get(provider)
        return self.api_keys.get(provider) or (os.environ.get(env) if env else None)


def _path() -> Path:
    return DATA_DIR / "summary-settings.json"


def load_settings() -> SummarySettings:
    path = _path()
    if not path.exists():
        return SummarySettings()
    return SummarySettings.model_validate_json(path.read_text())


def save_settings(settings: SummarySettings) -> None:
    # Holds API keys, so it's created readable by this user only.
    path = _path()
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(settings.model_dump(), f, indent=2)
    tmp.replace(path)
