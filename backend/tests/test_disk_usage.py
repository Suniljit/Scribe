import json

import pytest
from huggingface_hub import constants

from app import disk_usage, summary_settings


@pytest.fixture
def caches(tmp_path, monkeypatch):
    hub = tmp_path / "hub"
    ollama = tmp_path / "ollama"
    monkeypatch.setattr(constants, "HF_HUB_CACHE", str(hub))
    monkeypatch.setenv("OLLAMA_MODELS", str(ollama))
    monkeypatch.setattr(disk_usage.torch.hub, "get_dir", lambda: str(tmp_path / "th"))
    monkeypatch.setattr(
        disk_usage, "load_settings", lambda: summary_settings.SummarySettings()
    )
    monkeypatch.setattr(disk_usage, "_busy", lambda: False)
    return hub, ollama


def _repo(hub, name, size):
    folder = hub / ("models--" + name.replace("/", "--"))
    (folder / "blobs").mkdir(parents=True)
    (folder / "blobs" / "abc").write_bytes(b"x" * size)
    (folder / "snapshots").mkdir()
    (folder / "snapshots" / "model").symlink_to(folder / "blobs" / "abc")
    return folder


def _manifest(ollama, model, tag, digests):
    path = ollama / "manifests" / "registry.ollama.ai" / "library" / model / tag
    path.parent.mkdir(parents=True)
    config, *layers = [{"digest": f"sha256:{d}"} for d in digests]
    path.write_text(json.dumps({"config": config, "layers": layers}))
    for digest in digests:
        blob = ollama / "blobs" / f"sha256-{digest}"
        blob.parent.mkdir(exist_ok=True)
        blob.write_bytes(b"x" * 10)
    return path


def test_lists_only_scribes_models_that_are_there(caches):
    hub, _ = caches
    _repo(hub, "mlx-community/parakeet-tdt-0.6b-v2", 100)
    _repo(hub, "someone/elses-model", 500)

    assert [(m.id, m.size) for m in disk_usage.models()] == [("transcription", 100)]


def test_removing_leaves_other_apps_models(caches):
    hub, _ = caches
    ours = _repo(hub, "Systran/faster-whisper-large-v3", 100)
    theirs = _repo(hub, "Systran/faster-whisper-small", 100)

    disk_usage.remove_model("whisper")

    assert not ours.exists()
    assert theirs.exists()


def test_an_unknown_id_removes_nothing(caches):
    hub, _ = caches
    folder = _repo(hub, "mlx-community/parakeet-tdt-0.6b-v2", 100)

    disk_usage.remove_model("../..")

    assert folder.exists()


def test_refuses_while_busy(caches, monkeypatch):
    hub, _ = caches
    folder = _repo(hub, "mlx-community/parakeet-tdt-0.6b-v2", 100)
    monkeypatch.setattr(disk_usage, "_busy", lambda: True)

    with pytest.raises(disk_usage.Busy):
        disk_usage.remove_model("transcription")
    assert folder.exists()


def test_ollama_files_shared_with_another_model_stay(caches):
    _, ollama = caches
    ours = _manifest(ollama, "gemma4", "e4b", ["own", "shared"])
    theirs = _manifest(ollama, "other", "latest", ["their", "shared"])

    disk_usage.remove_model("ollama")

    assert not ours.exists()
    assert not (ollama / "blobs" / "sha256-own").exists()
    assert theirs.exists()
    assert (ollama / "blobs" / "sha256-shared").exists()


def test_nothing_of_ollamas_goes_if_a_model_cant_be_read(caches):
    _, ollama = caches
    ours = _manifest(ollama, "gemma4", "e4b", ["own"])
    _manifest(ollama, "other", "latest", ["their"]).write_text("damaged")

    disk_usage.remove_model("ollama")

    assert ours.exists()
    assert (ollama / "blobs" / "sha256-own").exists()
