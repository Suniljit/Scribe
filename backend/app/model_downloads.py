"""Fetches the speech and speaker models ahead of time, for the first launch
guide. Without it, each one downloads the first time it's needed."""

import logging
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from huggingface_hub import (
    constants,
    get_hf_file_metadata,
    hf_hub_download,
    hf_hub_url,
    try_to_load_from_cache,
)

from app.config import (
    NEMOTRON,
    NEMOTRON_REPO,
    NEMOTRON_REVISION,
    PARAKEET,
    PARAKEET_REPO,
    SPEAKER_MODEL,
    TRANSCRIPTION_MODEL,
)
from app.voices import EMBEDDING_MODEL

_log = logging.getLogger(__name__)
_PROGRESS_SECONDS = 0.5


@dataclass(frozen=True)
class _Model:
    label: str
    size: str
    repo: str
    files: tuple[str, ...]
    revision: str | None = None


def _models() -> list[_Model]:
    """The models this Mac uses by default, with the files their loaders ask for.
    Whisper, used on other machines, still downloads when first needed."""
    models = []
    if TRANSCRIPTION_MODEL == PARAKEET:
        models.append(
            _Model(
                "Transcription (Parakeet)",
                "2.5 GB",
                PARAKEET_REPO,
                ("config.json", "model.safetensors"),
            )
        )
    if SPEAKER_MODEL == NEMOTRON:
        models.append(
            _Model(
                "Speaker labels",
                "200 MB",
                NEMOTRON_REPO,
                ("model.safetensors",),
                NEMOTRON_REVISION,
            )
        )
    models.append(
        _Model(
            "Speaker labels while recording",
            "27 MB",
            EMBEDDING_MODEL,
            ("pytorch_model.bin",),
        )
    )
    return models


def _is_downloaded(model: _Model) -> bool:
    return all(
        isinstance(
            try_to_load_from_cache(model.repo, file, revision=model.revision), str
        )
        for file in model.files
    )


_lock = threading.Lock()
_download: dict[str, Any] | None = None


def status() -> dict[str, Any]:
    with _lock:
        download = dict(_download) if _download else None
    return {
        "models": [
            {"label": m.label, "size": m.size, "ready": _is_downloaded(m)}
            for m in _models()
        ],
        "download": download,
    }


def start_download() -> None:
    global _download
    with _lock:
        if _download and _download["active"]:
            return
        _download = {"active": True, "percent": 0, "error": None}
    threading.Thread(target=_run_download, daemon=True).start()


def _run_download() -> None:
    error = None
    try:
        _fetch([m for m in _models() if not _is_downloaded(m)])
    except Exception:  # noqa: BLE001
        # No connection, a full disk, or Hugging Face being down.
        _log.exception("Couldn't download the models")
        error = (
            "The download stopped. Check your internet connection and free disk "
            "space, then try again to continue where it left off."
        )
    _update(active=False, error=error)


def _fetch(models: list[_Model]) -> None:
    total = sum(
        get_hf_file_metadata(hf_hub_url(m.repo, file, revision=m.revision)).size or 0
        for m in models
        for file in m.files
    )
    with watch(
        lambda: cached_bytes([m.repo for m in models]),
        total,
        lambda percent: _update(percent=percent),
    ):
        for model in models:
            for file in model.files:
                hf_hub_download(model.repo, file, revision=model.revision)


def cached_bytes(repos: list[str]) -> int:
    """Read from the cache folder, partial files included, because
    hf_hub_download doesn't report how far it has got."""
    size = 0
    for repo in repos:
        folder = "models--" + repo.replace("/", "--")
        for blob in Path(constants.HF_HUB_CACHE, folder, "blobs").glob("*"):
            try:
                stat = blob.stat()
                # A file written out of order looks full size before it is.
                size += min(stat.st_size, stat.st_blocks * 512)
            except FileNotFoundError:
                pass  # Renamed once it was complete.
    return size


@contextmanager
def watch(
    downloaded: Callable[[], int], total: int, report: Callable[[int], None]
) -> Iterator[None]:
    """Reports the percentage downloaded while the block runs."""
    done = threading.Event()

    def poll() -> None:
        while not done.wait(_PROGRESS_SECONDS):
            if total:
                report(min(99, int(100 * downloaded() / total)))

    watcher = threading.Thread(target=poll)
    watcher.start()
    try:
        yield
    finally:
        done.set()
        watcher.join()


def _update(**changes: Any) -> None:
    with _lock:
        if _download is not None:
            _download.update(changes)
