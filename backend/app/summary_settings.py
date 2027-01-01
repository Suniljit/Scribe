import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.config import DATA_DIR, LOCAL_SUMMARY_MODEL
from app.storage import write_private

# Less accurate than the default, so no longer offered.
RETIRED_LOCAL_MODELS = (
    "mlx-community/gemma-4-e4b-it-4bit",
    "mlx-community/gemma-4-E2B-it-qat-4bit",
)

KeySource = Literal["saved", "environment"]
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
        model = self.models.get(provider)
        # Earlier versions saved Ollama names, like "gemma4:e4b", and offered a
        # model that is gone from the list.
        if provider == "local" and model and ("/" not in model or model in RETIRED_LOCAL_MODELS):
            model = None
        return model or DEFAULT_MODELS[provider]

    def key_for(self, provider: Provider) -> str | None:
        return self.api_keys.get(provider) or self._env_key(provider)

    def key_source(self, provider: Provider) -> KeySource | None:
        if self.api_keys.get(provider):
            return "saved"
        return "environment" if self._env_key(provider) else None

    @staticmethod
    def _env_key(provider: Provider) -> str | None:
        env = _KEY_ENV.get(provider)
        return os.environ.get(env) or None if env else None


def _path() -> Path:
    return DATA_DIR / "summary-settings.json"


def load_settings() -> SummarySettings:
    path = _path()
    if not path.exists():
        return SummarySettings()
    return SummarySettings.model_validate_json(path.read_text())


def save_settings(settings: SummarySettings) -> None:
    # Holds API keys.
    write_private(_path(), settings.model_dump_json(indent=2))
