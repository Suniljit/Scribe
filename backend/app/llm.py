"""Asks a language model for JSON that matches a schema, either on this
machine through Ollama or from a hosted provider."""

import json
import math
from typing import Any

import httpx

from app.config import OLLAMA_URL
from app.errors import LLMError
from app.summary_settings import Provider

MAX_OUTPUT_TOKENS = 4096
# Room for the transcript of a meeting of about two hours. Longer ones are
# summarized in parts, since context memory comes out of the Mac's own RAM.
LOCAL_CONTEXT_TOKENS = 32768
# Local models on a base M-series chip can take minutes on a long meeting.
_TIMEOUT = httpx.Timeout(1800, connect=10)

_CHAT_URLS: dict[Provider, str] = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
}
_NAMES: dict[Provider, str] = {
    "local": "Ollama",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "openrouter": "OpenRouter",
}


def estimate_tokens(text: str) -> int:
    # A cleaned transcript measured 3.6 characters a token on Gemma 4. 3 leaves
    # a margin, since Ollama silently cuts a prompt that doesn't fit.
    return math.ceil(len(text) / 3)


def generate_json(
    provider: Provider,
    model: str,
    api_key: str | None,
    system: str,
    prompt: str,
    schema: dict,
) -> dict[str, Any]:
    if provider != "local" and not api_key:
        raise LLMError(f"Add your {_NAMES[provider]} API key in Settings first.")
    try:
        if provider == "local":
            text = _ollama(model, system, prompt, schema)
        elif provider == "anthropic":
            text = _anthropic(model, api_key or "", system, prompt, schema)
        else:
            text = _chat_completions(
                provider, model, api_key or "", system, prompt, schema
            )
    except httpx.ConnectError as exc:
        if provider == "local":
            raise LLMError("Ollama stopped while it was working. Try again.") from exc
        raise LLMError(f"Couldn't reach {_NAMES[provider]}.") from exc
    except httpx.TimeoutException as exc:
        raise LLMError(f"{_NAMES[provider]} took too long to answer.") from exc
    except httpx.HTTPError as exc:
        raise LLMError(f"The connection to {_NAMES[provider]} failed.") from exc

    try:
        result = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LLMError("The model's answer wasn't usable. Try again.") from exc
    if not isinstance(result, dict):
        raise LLMError("The model's answer wasn't usable. Try again.")
    return result


def _raise_for_status(provider: Provider, model: str, response: httpx.Response) -> None:
    if response.is_success:
        return
    try:
        error = response.json().get("error")
        detail = error.get("message") if isinstance(error, dict) else error
    except (ValueError, AttributeError):
        detail = None
    raise _status_error(provider, model, response.status_code, detail)


def _status_error(
    provider: Provider, model: str, status: int, detail: str | None
) -> LLMError:
    name = _NAMES[provider]
    if status in (401, 403):
        return LLMError(f"{name} rejected the API key. Check it in Settings.")
    if status == 404:
        if provider == "local":
            return LLMError(f"{model} isn't downloaded yet. Get it in Settings.")
        return LLMError(f"{name} has no model called {model}. Check it in Settings.")
    if status == 429:
        return LLMError(f"{name} says you've hit a rate or spending limit.")
    return LLMError(f"{name} returned an error: {detail or f'status {status}'}")


def _ollama(model: str, system: str, prompt: str, schema: dict) -> str:
    needed = estimate_tokens(system + prompt) + MAX_OUTPUT_TOKENS
    context = min(math.ceil(needed / 4096) * 4096, LOCAL_CONTEXT_TOKENS)
    response = httpx.post(
        f"{OLLAMA_URL}/api/chat",
        timeout=_TIMEOUT,
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "format": schema,
            "stream": False,
            "think": False,
            # Covers the gap between the parts of a long meeting. The model is
            # unloaded as soon as the summary is done (see ollama.session).
            "keep_alive": "5m",
            "options": {
                "num_ctx": context,
                "num_predict": MAX_OUTPUT_TOKENS,
                "temperature": 0.2,
            },
        },
    )
    _raise_for_status("local", model, response)
    body = response.json()
    if body.get("done_reason") == "length":
        raise LLMError("The model ran on for too long and was stopped. Try again.")
    return body["message"]["content"]


def _chat_completions(
    provider: Provider, model: str, api_key: str, system: str, prompt: str, schema: dict
) -> str:
    body: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "summary", "strict": True, "schema": schema},
        },
    }
    if provider == "openrouter":
        # Only route to hosts that enforce the schema.
        body["provider"] = {"require_parameters": True}
    response = httpx.post(
        _CHAT_URLS[provider],
        timeout=_TIMEOUT,
        headers={"Authorization": f"Bearer {api_key}"},
        json=body,
    )
    _raise_for_status(provider, model, response)
    choices = response.json().get("choices") or [{}]
    choice = choices[0]
    content = (choice.get("message") or {}).get("content")
    if choice.get("finish_reason") == "length" or not content:
        raise LLMError(f"{_NAMES[provider]} didn't return a complete summary.")
    return content


def _anthropic(model: str, api_key: str, system: str, prompt: str, schema: dict) -> str:
    import anthropic

    request: dict[str, Any] = {}
    # Lets another Claude model answer if this one declines. Haiku and older
    # models don't take the parameter.
    if model.startswith(("claude-opus-5", "claude-fable-5", "claude-sonnet-5-")):
        request = {
            "betas": ["server-side-fallback-2026-07-01"],
            "fallbacks": "default",
        }
    try:
        with anthropic.Anthropic(api_key=api_key).beta.messages.stream(
            model=model,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"format": {"type": "json_schema", "schema": schema}},
            **request,
        ) as stream:
            message = stream.get_final_message()
    except anthropic.APIStatusError as exc:
        raise _status_error("anthropic", model, exc.status_code, exc.message) from exc
    except anthropic.APIConnectionError as exc:
        raise LLMError("Couldn't reach Anthropic.") from exc
    if message.stop_reason != "end_turn":
        raise LLMError("Anthropic didn't return a complete summary. Try again.")
    return "".join(block.text for block in message.content if block.type == "text")
