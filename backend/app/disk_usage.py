"""What Scribe's models and recordings take up, and removing them.

The model caches are shared with other apps, so only the models listed here, which
Scribe itself used, can ever be removed."""

import json
import logging
import os
import shutil
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from huggingface_hub import constants

from app import local_model, model_downloads, storage, transcription
from app.config import (
    DATA_DIR,
    NEMOTRON_REPO,
    PARAKEET_REPO,
    RECORDINGS_DIR,
)
from app.model_lists import LOCAL_MODELS
from app.models import RecordingStatus
from app.summary_settings import RETIRED_LOCAL_MODELS, load_settings

_log = logging.getLogger(__name__)

_WHISPER_MODELS = (
    "Systran/faster-whisper-large-v3",
    "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
)
# Lined Whisper's words up with the audio.
_WHISPER_ALIGN_FILE = "wav2vec2_fairseq_base_ls960_asr_ls960.pth"
# Downloaded with a Hugging Face key before the speaker model shipped with Scribe.
_PYANNOTE_MODELS = (
    "pyannote/speaker-diarization-community-1",
    "pyannote/speaker-diarization-3.1",
    "pyannote/segmentation-3.0",
    "pyannote/wespeaker-voxceleb-resnet34-LM",
)
_OLLAMA_MODEL = ("gemma4", "e4b")


class Busy(Exception):
    """A model may be in use."""


@dataclass(frozen=True)
class Item:
    """One row in Settings."""

    id: str
    name: str
    detail: str
    size: int
    # What removing it deletes.
    paths: tuple[Path, ...]


def models() -> list[Item]:
    """The models on this computer that Scribe uses or used to."""
    summary = load_settings().model_for("local")
    items = [
        _hub_item(
            "transcription",
            "Transcription (Parakeet)",
            "Downloads again the next time you transcribe.",
            [PARAKEET_REPO],
        ),
        _hub_item(
            "speakers",
            "Speaker labels (Nemotron)",
            "Downloads again the next time it's needed.",
            [NEMOTRON_REPO],
        ),
        _hub_item(
            "summary",
            f"Summaries ({summary.split('/')[-1]})",
            "To use it again, download it under Summaries.",
            [summary],
        ),
        _hub_item(
            "earlier-summary",
            "Earlier summary models",
            "Not the model chosen for summaries now.",
            [
                repo
                for repo in (*(m.id for m in LOCAL_MODELS), *RETIRED_LOCAL_MODELS)
                if repo != summary
            ],
        ),
        _hub_item(
            "whisper",
            "Old Whisper transcription models",
            "Scribe no longer uses them.",
            _WHISPER_MODELS,
            [_torch_cache() / "hub" / "checkpoints" / _WHISPER_ALIGN_FILE],
        ),
        _hub_item(
            "pyannote",
            "Old speaker models",
            "Scribe no longer uses them.",
            _PYANNOTE_MODELS,
        ),
        _ollama_item(),
    ]
    return [item for item in items if item.paths]


def _torch_cache() -> Path:
    """Where PyTorch, which Scribe no longer installs, kept its downloads."""
    cache = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(os.environ.get("TORCH_HOME") or Path(cache) / "torch")


def remove_model(model_id: str) -> None:
    if _busy():
        raise Busy
    for item in models():
        if item.id != model_id:
            continue
        if model_id == "transcription":
            transcription.release_models()
        for path in item.paths:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)


def _busy() -> bool:
    download = model_downloads.status()["download"]
    return (
        (download is not None and download["active"])
        or local_model.is_downloading()
        or local_model.is_busy()
        or transcription.is_busy()
        or any(meta.status != RecordingStatus.STOPPED for meta in storage.list_meta())
    )


def _hub_item(
    item_id: str,
    name: str,
    detail: str,
    repos: Iterable[str],
    files: Iterable[Path] = (),
) -> Item:
    """Models in the Hugging Face cache, and any other files that go with them."""
    paths = [
        Path(constants.HF_HUB_CACHE, "models--" + repo.replace("/", "--"))
        # A saved model name only counts if it is a repo, "owner/name".
        for repo in repos
        if repo.count("/") == 1 and ".." not in repo
    ]
    present = tuple(path for path in (*paths, *files) if path.exists())
    return Item(item_id, name, detail, sum(map(_size, present)), present)


def _ollama_item() -> Item:
    """The summary model earlier versions had Ollama download. Ollama stores
    files that models share once, so those another model uses stay."""
    root = Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")
    manifests = root / "manifests"
    ours = manifests.joinpath("registry.ollama.ai", "library", *_OLLAMA_MODEL)
    paths: tuple[Path, ...] = ()
    if ours.is_file():
        try:
            shared: set[str] = set()
            for other in manifests.rglob("*"):
                if other != ours and other.is_file() and other.name != ".DS_Store":
                    shared |= _digests(other)
            blobs = (
                root / "blobs" / digest.replace(":", "-")
                for digest in _digests(ours) - shared
            )
            paths = (*(blob for blob in blobs if blob.is_file()), ours)
        except (OSError, ValueError, KeyError, TypeError):
            # Without knowing what other models use, nothing is safe to delete.
            _log.warning("Couldn't read Ollama's models", exc_info=True)
    return Item(
        "ollama",
        "Old Ollama summary model (gemma4:e4b)",
        "Scribe no longer uses it, but other apps that use Ollama might.",
        sum(map(_size, paths)),
        paths,
    )


def _digests(manifest: Path) -> set[str]:
    content = json.loads(manifest.read_bytes())
    parts = [content["config"], *content["layers"]]
    return {part["digest"] for part in parts if part["digest"].startswith("sha256:")}


def _size(path: Path) -> int:
    """Bytes on disk. Links aren't followed, so nothing is counted twice."""
    files = path.rglob("*") if path.is_dir() else [path]
    total = 0
    for file in files:
        try:
            stat = file.lstat()
        except FileNotFoundError:
            continue
        if not file.is_symlink() and not file.is_dir():
            total += stat.st_size
    return total


def audio_bytes(recording_id: str | None = None) -> int:
    pattern = f"{recording_id}.*" if recording_id else "*"
    return sum(
        _size(path)
        for path in RECORDINGS_DIR.glob(pattern)
        if path.suffix in (".flac", ".wav", ".tmp")
    )


def data_bytes() -> int:
    return _size(DATA_DIR)
