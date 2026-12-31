"""The summary models Settings offers to choose from, so that nobody has to type a
model's name."""

import re
from collections.abc import Iterable

import httpx
from pydantic import BaseModel

from app.config import LOCAL_SUMMARY_MODEL
from app.errors import LLMError
from app.llm import NAMES, status_error
from app.summary_settings import Provider


class ModelChoice(BaseModel):
    id: str
    name: str


# Models for this computer that fit a Mac with 16 GB (ADR 0019 has the
# measurements). The default comes first. E2B has not been tried in Scribe.
LOCAL_MODELS = (
    ModelChoice(id=LOCAL_SUMMARY_MODEL, name="Gemma 4 E4B (default, 7 GB)"),
    ModelChoice(
        id="mlx-community/gemma-4-e4b-it-4bit",
        name="Gemma 4 E4B, less accurate (5 GB)",
    ),
    ModelChoice(
        id="mlx-community/gemma-4-E2B-it-qat-4bit",
        name="Gemma 4 E2B, untested (4 GB)",
    ),
)

_TIMEOUT = httpx.Timeout(20, connect=10)
# OpenAI's list says nothing about what a model can do, so it goes by name.
_OPENAI_CHAT = re.compile(r"(gpt-|o\d)")
# Models that aren't for chat, or can't be made to answer in a schema here.
_OPENAI_OTHER = re.compile(
    r"audio|realtime|transcribe|tts|image|search|instruct|codex|moderation"
    r"|embedding|deep-research|-pro\b|gpt-3\.5|gpt-4($|-)"
)


def list_models(provider: Provider, api_key: str | None) -> list[ModelChoice]:
    if provider == "local":
        return list(LOCAL_MODELS)
    # OpenRouter's list is public. The others need the key.
    if provider != "openrouter" and not api_key:
        raise LLMError(f"Add your {NAMES[provider]} API key to choose another model.")
    try:
        if provider == "anthropic":
            return _anthropic(api_key or "")
        if provider == "openai":
            return _openai(api_key or "")
        return _openrouter()
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise LLMError(
            f"Couldn't get the list of models from {NAMES[provider]}."
        ) from exc


def _get(provider: Provider, url: str, headers: dict[str, str]) -> list[dict]:
    response = httpx.get(url, headers=headers, timeout=_TIMEOUT)
    if not response.is_success:
        raise status_error(provider, "", response.status_code, None)
    return response.json()["data"]


def _openai(api_key: str) -> list[ModelChoice]:
    models = _get(
        "openai",
        "https://api.openai.com/v1/models",
        {"Authorization": f"Bearer {api_key}"},
    )
    ids = [
        model["id"]
        for model in sorted(models, key=lambda m: m.get("created") or 0, reverse=True)
        if _OPENAI_CHAT.match(model["id"]) and not _OPENAI_OTHER.search(model["id"])
    ]
    return _choices((i, i) for i in ids)


def _openrouter() -> list[ModelChoice]:
    models = _get("openrouter", "https://openrouter.ai/api/v1/models", {})
    # Summaries are only sent to models that can be held to a schema.
    return _choices(
        (model["id"], model.get("name") or model["id"])
        for model in sorted(models, key=lambda m: m["id"])
        if "structured_outputs" in (model.get("supported_parameters") or [])
    )


def _anthropic(api_key: str) -> list[ModelChoice]:
    import anthropic

    try:
        models = list(anthropic.Anthropic(api_key=api_key).models.list(limit=1000))
    except anthropic.APIStatusError as exc:
        raise status_error("anthropic", "", exc.status_code, exc.message) from exc
    except anthropic.APIConnectionError as exc:
        raise LLMError("Couldn't reach Anthropic.") from exc
    return _choices(
        (model.id, model.display_name or model.id)
        for model in models
        if getattr(model, "lifecycle", None) != "retired"
        and (
            model.capabilities is None
            or model.capabilities.structured_outputs.supported
        )
    )


def _choices(pairs: Iterable[tuple[str, str]]) -> list[ModelChoice]:
    return [ModelChoice(id=i, name=name) for i, name in pairs]
