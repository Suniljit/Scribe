"""Runs Ollama only while Scribe needs it, so that neither the model nor the
server holds memory between summaries (ADR 0011)."""

import atexit
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx

from app.config import DATA_DIR, OLLAMA_URL
from app.errors import LLMError

_START_TIMEOUT_SECONDS = 30
# The Mac app isn't always on PATH, least of all for an app started from the Dock.
_INSTALL_PATHS = (
    "/opt/homebrew/bin/ollama",
    "/usr/local/bin/ollama",
    "/Applications/Ollama.app/Contents/Resources/ollama",
    str(Path.home() / "Applications/Ollama.app/Contents/Resources/ollama"),
)

# What Scribe installs for itself when the Mac has no Ollama. Raising the version
# doesn't update copies that are already installed.
_RELEASE_URL = (
    "https://github.com/ollama/ollama/releases/download/v0.40.26/ollama-darwin.tgz"
)
_RELEASE_SHA256 = "9398294c675959cbe0e01aa87682dc01efd36a38d307eaa7ce1ba4bae040ab3c"
_OWN_DIR = DATA_DIR / "ollama"

_lock = threading.Lock()
_users = 0
_process: subprocess.Popen | None = None


def find_binary() -> str | None:
    found = shutil.which("ollama")
    paths = (*_INSTALL_PATHS, str(_OWN_DIR / "ollama"))
    return found or next((p for p in paths if os.access(p, os.X_OK)), None)


def can_install() -> bool:
    return sys.platform == "darwin"


def is_up() -> bool:
    try:
        return httpx.get(f"{OLLAMA_URL}/api/version", timeout=2).is_success
    except httpx.HTTPError:
        return False


def _loaded_models() -> set[str]:
    try:
        response = httpx.get(f"{OLLAMA_URL}/api/ps", timeout=5)
        return {m["name"] for m in response.json().get("models", [])}
    except (httpx.HTTPError, ValueError, KeyError):
        return set()


def is_loaded(model: str) -> bool:
    return _full_name(model) in _loaded_models()


def model_size(model: str) -> int | None:
    """Bytes on disk, or None if the model isn't downloaded. Asks Ollama, since
    how it lays out its files changes between versions."""
    with session():
        response = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=10)
        response.raise_for_status()
        for entry in response.json().get("models", []):
            if entry["name"] == _full_name(model):
                return entry["size"]
    return None


def _full_name(model: str) -> str:
    """Ollama lists an untagged name as "name:latest"."""
    return model if ":" in model.rsplit("/", 1)[-1] else f"{model}:latest"


def _start() -> None:
    global _process
    binary = find_binary()
    if binary is None:
        raise LLMError("Ollama isn't installed yet. See Settings.")
    _process = subprocess.Popen(
        [binary, "serve"],
        env={**os.environ, "OLLAMA_HOST": OLLAMA_URL},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + _START_TIMEOUT_SECONDS
    while time.monotonic() < deadline and _process.poll() is None:
        if is_up():
            return
        time.sleep(0.2)
    _stop()
    raise LLMError("Ollama didn't start. Try again.")


def _stop() -> None:
    global _process
    process, _process = _process, None
    if process is None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


atexit.register(_stop)


@contextmanager
def session(model: str | None = None) -> Iterator[None]:
    """Makes sure Ollama is up, and leaves things as they were: a server
    Scribe started is shut down, and one the user runs stays up but gives back
    the memory of `model` if it wasn't loaded before."""
    global _users
    with _lock:
        if not is_up():
            _start()
        unload = model is not None and not is_loaded(model)
        _users += 1
    try:
        yield
    finally:
        with _lock:
            _users -= 1
            if _users == 0:
                if _process is not None:
                    _stop()
                elif model is not None and unload:
                    _unload(model)


def _unload(model: str) -> None:
    try:
        httpx.post(
            f"{OLLAMA_URL}/api/generate",
            json={"model": model, "keep_alive": 0},
            timeout=30,
        )
    except httpx.HTTPError:
        pass  # Ollama unloads idle models by itself after a few minutes.


# --- Download ---

_download_lock = threading.Lock()
_download: dict[str, Any] | None = None


def status(model: str) -> dict[str, Any]:
    with _download_lock:
        download = dict(_download) if _download else None
    installed = find_binary() is not None or is_up()
    downloading = download is not None and download["active"]
    try:
        ready = installed and not downloading and model_size(model) is not None
    except (LLMError, httpx.HTTPError):
        ready = False
    return {
        "installed": installed,
        "can_install": can_install(),
        "model_ready": ready,
        "download": download,
    }


def start_download(model: str) -> None:
    global _download
    with _download_lock:
        if _download and _download["active"]:
            return
        _download = {"active": True, "step": "model", "percent": 0, "error": None}
    threading.Thread(target=_run_download, args=(model,), daemon=True).start()


def _run_download(model: str) -> None:
    error = None
    try:
        if find_binary() is None and not is_up() and can_install():
            _install()
        with session(model):
            error = _pull(model)
    except LLMError as exc:
        error = str(exc)
    except (httpx.HTTPError, ValueError):
        error = "The download stopped. Try again to continue where it left off."
    except (OSError, tarfile.TarError) as exc:
        error = f"Couldn't install Ollama: {exc}"
    _update_download(active=False, error=error)


def _install() -> None:
    """Downloads Ollama into Scribe's data folder. It only appears there once
    it's complete, so quitting partway can't leave a broken copy."""
    _update_download(step="ollama")
    partial = _OWN_DIR.with_suffix(".partial")
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir(parents=True)
    try:
        archive = partial / "ollama.tgz"
        _fetch_release(archive)
        unpacked = partial / "unpacked"
        with tarfile.open(archive) as tar:
            tar.extractall(unpacked, filter="data")
        shutil.rmtree(_OWN_DIR, ignore_errors=True)
        unpacked.rename(_OWN_DIR)
    finally:
        shutil.rmtree(partial, ignore_errors=True)
    _update_download(step="model", percent=0)


def _fetch_release(archive: Path) -> None:
    digest = hashlib.sha256()
    with (
        httpx.stream(
            "GET", _RELEASE_URL, timeout=60, follow_redirects=True
        ) as response,
        archive.open("wb") as file,
    ):
        response.raise_for_status()
        total = int(response.headers["content-length"])
        for chunk in response.iter_bytes(1024 * 1024):
            file.write(chunk)
            digest.update(chunk)
            _update_download(percent=int(100 * file.tell() / total))
    if digest.hexdigest() != _RELEASE_SHA256:
        raise LLMError("The Ollama download was damaged. Try again.")


def _pull(model: str) -> str | None:
    timeout = httpx.Timeout(300, connect=10)
    with httpx.stream(
        "POST", f"{OLLAMA_URL}/api/pull", json={"model": model}, timeout=timeout
    ) as response:
        for line in response.iter_lines():
            event = json.loads(line) if line else {}
            if event.get("error"):
                return str(event["error"])
            # The weights are nearly the whole download. Small layers would
            # make the bar jump back and forth.
            if event.get("total", 0) > 1_000_000_000:
                done = event.get("completed", 0) / event["total"]
                _update_download(percent=int(100 * done))
    return None


def _update_download(**changes: Any) -> None:
    with _download_lock:
        if _download is not None:
            _download.update(changes)
