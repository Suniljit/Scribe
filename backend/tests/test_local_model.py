"""The helper process that runs the local summary model, with a stand-in for it."""

import json

import pytest

from app import local_model
from app.errors import LLMError

# Answers like summarizer/worker.py. The prompt says how to behave.
WORKER = """
import json, sys
for line in sys.stdin:
    prompt = json.loads(line)["prompt"]
    if prompt == "die":
        sys.exit(1)
    reply = {"text": '{"a": 1}', "finish_reason": "stop"}
    if prompt == "too long":
        reply["finish_reason"] = "length"
    if prompt == "fail":
        reply = {"error": "RuntimeError: out of memory"}
    print(json.dumps(reply), flush=True)
"""


@pytest.fixture
def model(tmp_path, monkeypatch):
    """A downloaded model and an installed helper."""
    (tmp_path / "worker.py").write_text(WORKER)
    folder = tmp_path / "model"
    folder.mkdir()
    for name in ("config.json", "tokenizer_config.json", "model.safetensors"):
        (folder / name).write_text("{}")
    python = tmp_path / "bin" / "python"
    python.parent.mkdir()
    python.symlink_to(local_model.sys.executable)
    monkeypatch.setattr(local_model, "SUMMARIZER_DIR", tmp_path)
    monkeypatch.setattr(local_model, "_ENV_DIR", tmp_path)
    monkeypatch.setattr(local_model, "_install", lambda: None)
    monkeypatch.setattr(local_model, "is_supported", lambda: True)
    monkeypatch.setattr(local_model, "snapshot_download", lambda *a, **k: str(folder))
    return folder


def generate(prompt: str) -> str:
    return local_model.generate("system", prompt, {}, 10, 0.2)


def test_the_helper_answers_and_is_gone_afterwards(model):
    with local_model.session("org/model"):
        worker = local_model._worker
        assert generate("hello") == '{"a": 1}'
        assert generate("again") == '{"a": 1}'
        assert local_model.is_busy()

    assert worker is not None and worker.poll() is not None
    assert not local_model.is_busy()


@pytest.mark.parametrize(
    ("prompt", "message"),
    [("die", "stopped while"), ("too long", "too long"), ("fail", "out of memory")],
)
def test_helper_problems_are_explained(model, prompt, message):
    with pytest.raises(LLMError, match=message), local_model.session("org/model"):
        generate(prompt)

    assert not local_model.is_busy()


def test_a_half_downloaded_model_is_not_ready(model):
    index = {"weight_map": {"a": "model-1.safetensors", "b": "model-2.safetensors"}}
    (model / "model.safetensors.index.json").write_text(json.dumps(index))
    (model / "model-1.safetensors").write_text("x")
    assert local_model.model_path("org/model") is None
    with (
        pytest.raises(LLMError, match="isn't downloaded"),
        local_model.session("org/model"),
    ):
        pass

    (model / "model-2.safetensors").write_text("x")
    assert local_model.model_path("org/model") == model


def test_download_reports_why_it_failed(model, monkeypatch):
    def fail(model):
        raise OSError("disk full")

    monkeypatch.setattr(local_model, "_download", None)
    monkeypatch.setattr(local_model, "_install", lambda: None)
    monkeypatch.setattr(local_model, "_fetch", fail)
    local_model._download = {"active": True, "step": "engine", "percent": 0}
    local_model._run_download("org/model")

    assert local_model._download["active"] is False
    assert "download stopped" in local_model._download["error"]
