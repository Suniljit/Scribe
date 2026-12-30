"""Runs the local summary model with MLX, on the Mac's GPU (ADR 0019).

The model runs in a helper process (summarizer/worker.py) that lives only as long
as a summary takes, so none of its memory is held in between. The helper has its
own environment, because mlx-lm and whisperx can't be installed together.
"""

import json
import logging
import os
import platform
import shutil
import subprocess
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from huggingface_hub import HfApi, snapshot_download

from app.config import BACKEND_DIR, LOCAL_SUMMARY_MODEL, LOCAL_SUMMARY_REVISION
from app.errors import LLMError
from app.model_downloads import cached_bytes, watch

_log = logging.getLogger(__name__)

SUMMARIZER_DIR = BACKEND_DIR / "summarizer"
# The packaged app keeps it outside the app bundle.
_ENV_DIR = Path(
    os.environ.get("SCRIBE_SUMMARIZER_ENV") or SUMMARIZER_DIR / ".venv"
).resolve()
_FILES = ("*.json", "*.safetensors", "*.jinja", "*.model")
# Local models on a base M-series chip can take minutes on a long meeting.
_ANSWER_TIMEOUT_SECONDS = 1800

# One model in memory at a time: a second summary waits for the first.
_session_lock = threading.Lock()
_worker: subprocess.Popen[str] | None = None


def is_supported() -> bool:
    # MLX needs Apple Silicon.
    return sys.platform == "darwin" and platform.machine() == "arm64"


def _python() -> Path:
    return _ENV_DIR / "bin" / "python"


def is_installed() -> bool:
    """Whether the packages that run the model are here."""
    return _python().exists()


def _install() -> None:
    """Installs or updates the helper's packages. Instant when nothing changed."""
    # Set by `uv run` for the backend. The packaged app's uv isn't on PATH.
    uv = os.environ.get("UV") or shutil.which("uv")
    if uv is None:
        raise LLMError("Couldn't find uv to set up the local model.")
    env: dict[str, str] = dict(os.environ)
    env["UV_PROJECT_ENVIRONMENT"] = str(_ENV_DIR)
    env.pop("VIRTUAL_ENV", None)
    result = subprocess.run(
        [uv, "sync", "--frozen", "--project", str(SUMMARIZER_DIR)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        _log.error("Couldn't install the summarizer:\n%s", result.stderr)
        raise LLMError(
            "Couldn't set up the local model. Check your internet connection and "
            "try again."
        )


def _revision(model: str) -> str | None:
    return LOCAL_SUMMARY_REVISION if model == LOCAL_SUMMARY_MODEL else None


def model_path(model: str) -> Path | None:
    """The model's folder, or None if it isn't fully downloaded."""
    try:
        path = Path(
            snapshot_download(
                model,
                revision=_revision(model),
                allow_patterns=list(_FILES),
                local_files_only=True,
            )
        )
    except (OSError, ValueError):
        return None
    # huggingface_hub returns the folder even when a download was cut short.
    index = path / "model.safetensors.index.json"
    if index.exists():
        weights = set(json.loads(index.read_text())["weight_map"].values())
    else:
        weights = {"model.safetensors"}
    needed = {"config.json", "tokenizer_config.json", *weights}
    return path if all((path / name).exists() for name in needed) else None


def model_size(model: str) -> int | None:
    """Bytes of weights, or None if the model isn't downloaded."""
    path = model_path(model)
    if path is None:
        return None
    return sum(file.stat().st_size for file in path.glob("*.safetensors"))


def is_busy() -> bool:
    """Whether a summary is being written now."""
    return _session_lock.locked()


@contextmanager
def session(model: str) -> Iterator[None]:
    """Keeps the model loaded for the calls to `generate` made inside, and gives
    its memory back afterwards."""
    global _worker
    if not is_supported():
        raise LLMError("Local summaries need a Mac with Apple Silicon.")
    with _session_lock:
        path = model_path(model)
        if path is None or not is_installed():
            raise LLMError(
                "The summary model isn't downloaded yet. Get it in Settings."
            )
        _install()
        _worker = subprocess.Popen(
            [str(_python()), str(SUMMARIZER_DIR / "worker.py"), str(path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            yield
        finally:
            worker, _worker = _worker, None
            _stop(worker)


def _stop(worker: subprocess.Popen[str]) -> None:
    worker.kill()
    worker.wait()
    for stream in (worker.stdin, worker.stdout):
        if stream:
            try:
                stream.close()
            except OSError:
                pass  # Unsent input for a helper that is already gone.


def generate(
    system: str, prompt: str, schema: dict, max_tokens: int, temperature: float
) -> str:
    """Only inside a `session`."""
    worker = _worker
    if worker is None or worker.stdin is None or worker.stdout is None:
        raise RuntimeError("generate() needs a session")
    request = {
        "system": system,
        "prompt": prompt,
        "schema": schema,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    timer = threading.Timer(_ANSWER_TIMEOUT_SECONDS, worker.kill)
    timer.start()
    try:
        worker.stdin.write(json.dumps(request) + "\n")
        worker.stdin.flush()
        line = worker.stdout.readline()
    except OSError:
        line = ""
    finally:
        timer.cancel()
    if not line:
        raise LLMError(
            "The local model stopped while it was working. Close some apps and "
            "try again."
        )
    reply = json.loads(line)
    if "error" in reply:
        _log.error("The local model failed: %s", reply["error"])
        raise LLMError(f"The local model failed: {reply['error']}")
    if reply["finish_reason"] == "length":
        raise LLMError("The model ran on for too long and was stopped. Try again.")
    return reply["text"]


# --- Download ---

_download_lock = threading.Lock()
_download: dict[str, Any] | None = None


def status(model: str) -> dict[str, Any]:
    with _download_lock:
        download = dict(_download) if _download else None
    downloading = download is not None and download["active"]
    return {
        "supported": is_supported(),
        "model_ready": not downloading
        and is_installed()
        and model_path(model) is not None,
        "download": download,
    }


def start_download(model: str) -> None:
    global _download
    with _download_lock:
        if not is_supported() or (_download and _download["active"]):
            return
        _download = {"active": True, "step": "engine", "percent": 0, "error": None}
    threading.Thread(target=_run_download, args=(model,), daemon=True).start()


def _run_download(model: str) -> None:
    error = None
    try:
        _install()
        _fetch(model)
    except LLMError as exc:
        error = str(exc)
    except Exception:  # noqa: BLE001
        # No connection, a full disk, a wrong model name or Hugging Face down.
        _log.exception("Couldn't download the summary model")
        error = (
            "The download stopped. Check the model name, your internet connection "
            "and free disk space, then try again to continue where it left off."
        )
    _update_download(active=False, error=error)


def _fetch(model: str) -> None:
    _update_download(step="model")
    info = HfApi().model_info(model, revision=_revision(model), files_metadata=True)
    total = sum(
        file.size or 0
        for file in info.siblings or []
        if Path(file.rfilename).suffix in {p.removeprefix("*") for p in _FILES}
    )
    with watch(
        lambda: cached_bytes([model]),
        total,
        lambda percent: _update_download(percent=percent),
    ):
        snapshot_download(model, revision=info.sha, allow_patterns=list(_FILES))
    # A pinned default is found by its revision. Others are found through "main",
    # which downloading by commit doesn't record.
    if _revision(model) is None:
        snapshot_download(model, allow_patterns=list(_FILES))


def _update_download(**changes: Any) -> None:
    with _download_lock:
        if _download is not None:
            _download.update(changes)


def remove_ollama_copy(data_dir: Path) -> None:
    """Earlier versions downloaded Ollama, about 200 MB, into the data folder."""
    for name in ("ollama", "ollama.partial"):
        shutil.rmtree(data_dir / name, ignore_errors=True)
