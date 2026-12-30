import hashlib
import io
import tarfile
from contextlib import nullcontext

import httpx
import pytest

from app import ollama


@pytest.fixture
def release(tmp_path, monkeypatch):
    """A Mac without Ollama, and a small stand-in for the release to download."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        info = tarfile.TarInfo("ollama")
        info.mode, info.size = 0o755, 2
        tar.addfile(info, io.BytesIO(b"ok"))
    data = buffer.getvalue()
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=data))
    )
    monkeypatch.setattr(ollama.httpx, "stream", client.stream)
    monkeypatch.setattr(ollama, "_RELEASE_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(ollama, "_OWN_DIR", tmp_path / "ollama")
    monkeypatch.setattr(ollama, "_INSTALL_PATHS", ())
    monkeypatch.setattr(ollama.shutil, "which", lambda _: None)
    monkeypatch.setattr(ollama, "is_up", lambda: False)
    monkeypatch.setattr(ollama, "can_install", lambda: True)
    monkeypatch.setattr(
        ollama, "_download", {"active": True, "step": "model", "percent": 0}
    )
    monkeypatch.setattr(ollama, "session", lambda model: nullcontext())
    monkeypatch.setattr(ollama, "_pull", lambda model: None)
    return tmp_path


def test_downloading_the_model_installs_ollama_first(release):
    ollama._run_download("m")

    assert ollama.find_binary() == str(release / "ollama" / "ollama")
    assert ollama._download == {
        "active": False,
        "step": "model",
        "percent": 0,
        "error": None,
    }
    assert [p.name for p in release.iterdir()] == ["ollama"]


def test_a_damaged_download_is_not_installed(release, monkeypatch):
    monkeypatch.setattr(ollama, "_RELEASE_SHA256", "0" * 64)
    ollama._run_download("m")

    assert ollama._download is not None
    assert "damaged" in ollama._download["error"]
    assert ollama.find_binary() is None
    assert list(release.iterdir()) == []


def test_an_installed_ollama_is_used(release, monkeypatch):
    monkeypatch.setattr(ollama.shutil, "which", lambda _: "/usr/local/bin/ollama")
    ollama._run_download("m")
    assert list(release.iterdir()) == []
