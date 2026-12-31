import httpx
import pytest

from app import model_lists, summary_settings
from app.errors import LLMError


def _answer(monkeypatch, status, data):
    def get(url, **_):
        return httpx.Response(status, json={"data": data})

    monkeypatch.setattr(model_lists.httpx, "get", get)


def test_the_default_is_offered_first_for_this_computer():
    models = model_lists.list_models("local", None)
    assert models[0].id == summary_settings.DEFAULT_MODELS["local"]


def test_openrouter_offers_only_models_that_keep_to_a_schema(monkeypatch):
    _answer(
        monkeypatch,
        200,
        [
            {
                "id": "b/yes",
                "name": "B",
                "supported_parameters": ["structured_outputs"],
            },
            {"id": "a/no", "name": "A", "supported_parameters": ["tools"]},
        ],
    )
    # Its list is public.
    assert [m.id for m in model_lists.list_models("openrouter", None)] == ["b/yes"]


def test_openai_offers_only_chat_models_newest_first(monkeypatch):
    ids = [
        "gpt-5",
        "gpt-6.2-sol",
        "text-embedding-3-large",
        "gpt-realtime",
        "gpt-4",
        "gpt-3.5-turbo",
        "whisper-1",
        "gpt-6.2-pro",
    ]
    _answer(monkeypatch, 200, [{"id": i, "created": n} for n, i in enumerate(ids)])
    models = model_lists.list_models("openai", "key")
    assert [m.id for m in models] == ["gpt-6.2-sol", "gpt-5"]


@pytest.mark.parametrize("provider", ["openai", "anthropic"])
def test_a_key_is_needed_where_the_list_is_private(provider):
    with pytest.raises(LLMError, match="API key"):
        model_lists.list_models(provider, None)


def test_a_rejected_key_is_reported(monkeypatch):
    _answer(monkeypatch, 401, [])
    with pytest.raises(LLMError, match="rejected the API key"):
        model_lists.list_models("openai", "wrong")
