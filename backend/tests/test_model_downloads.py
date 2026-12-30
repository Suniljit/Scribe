from types import SimpleNamespace

import pytest

from app import model_downloads


@pytest.fixture
def hub(monkeypatch, tmp_path):
    """A stand-in for Hugging Face that "downloads" into a temporary cache."""
    fetched: set[tuple[str, str]] = set()
    monkeypatch.setattr(model_downloads.constants, "HF_HUB_CACHE", str(tmp_path))
    monkeypatch.setattr(model_downloads, "_download", None)
    # An Apple Silicon Mac's models, wherever the tests run.
    monkeypatch.setattr(model_downloads, "TRANSCRIPTION_MODEL", model_downloads.PARAKEET)
    monkeypatch.setattr(model_downloads, "SPEAKER_MODEL", model_downloads.NEMOTRON)
    monkeypatch.setattr(
        model_downloads,
        "try_to_load_from_cache",
        lambda repo, file, revision=None: "path" if (repo, file) in fetched else None,
    )
    monkeypatch.setattr(
        model_downloads,
        "get_hf_file_metadata",
        lambda url: SimpleNamespace(size=10),
    )
    monkeypatch.setattr(
        model_downloads,
        "hf_hub_download",
        lambda repo, file, revision=None: fetched.add((repo, file)),
    )
    return fetched


def test_download_fetches_every_missing_file(hub):
    assert not any(m["ready"] for m in model_downloads.status()["models"])

    model_downloads._download = {"active": True, "percent": 0, "error": None}
    model_downloads._run_download()

    status = model_downloads.status()
    assert all(m["ready"] for m in status["models"])
    assert status["download"]["active"] is False
    assert status["download"]["error"] is None


def test_failed_download_says_why_and_can_be_retried(hub, monkeypatch):
    def offline(url):
        raise OSError("offline")

    monkeypatch.setattr(model_downloads, "get_hf_file_metadata", offline)

    model_downloads._download = {"active": True, "percent": 0, "error": None}
    model_downloads._run_download()

    download = model_downloads.status()["download"]
    assert download["active"] is False
    assert "try again" in download["error"]


def test_partial_files_count_toward_progress(hub, tmp_path):
    model = model_downloads._models()[-1]
    blobs = tmp_path / ("models--" + model.repo.replace("/", "--")) / "blobs"
    blobs.mkdir(parents=True)
    (blobs / "abc.incomplete").write_bytes(b"12345")

    assert model_downloads._downloaded_bytes([model]) == 5
