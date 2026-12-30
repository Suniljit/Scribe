import os
import threading
from pathlib import Path
from typing import Any

from app.config import RECORDINGS_DIR
from app.models import RecordingMeta

# Held while a recording's details are read, changed and saved, so a rename
# and another change made at the same time can't overwrite each other.
_meta_lock = threading.Lock()


def _meta_path(recording_id: str) -> Path:
    return RECORDINGS_DIR / f"{recording_id}.meta.json"


def save_meta(meta: RecordingMeta) -> None:
    # Swapped into place, since the recordings list can be read at any moment,
    # and one half-written file would break all of it.
    path = _meta_path(meta.id)
    tmp = path.with_name(f"{path.name}.{threading.get_ident()}.tmp")
    tmp.write_text(meta.model_dump_json(indent=2))
    tmp.replace(path)


def update_meta(recording_id: str, **changes: Any) -> RecordingMeta | None:
    with _meta_lock:
        meta = load_meta(recording_id)
        if meta is None:
            return None
        meta = meta.model_copy(update=changes)
        save_meta(meta)
        return meta


def rename(recording_id: str, name: str) -> RecordingMeta | None:
    """Saves a name the user typed."""
    with _meta_lock:
        meta = load_meta(recording_id)
        if meta is not None:
            meta.name, meta.named_by = name, "user"
            save_meta(meta)
        return meta


def name_from_summary(recording_id: str, title: str) -> None:
    """Leaves a name the user typed alone."""
    with _meta_lock:
        meta = load_meta(recording_id)
        if meta is not None and meta.named_by != "user":
            meta.name, meta.named_by = title, "summary"
            save_meta(meta)


def load_meta(recording_id: str) -> RecordingMeta | None:
    path = _meta_path(recording_id)
    if not path.exists():
        return None
    return RecordingMeta.model_validate_json(path.read_text())


def list_meta() -> list[RecordingMeta]:
    metas = [
        RecordingMeta.model_validate_json(p.read_text())
        for p in RECORDINGS_DIR.glob("*.meta.json")
    ]
    return sorted(metas, key=lambda m: m.created_at, reverse=True)


def write_private(path: Path, text: str) -> None:
    """For secrets: the file is created readable by this user only."""
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    tmp.replace(path)


def _note_path(recording_id: str) -> Path:
    return RECORDINGS_DIR / f"{recording_id}.notes.md"


def save_note(recording_id: str, text: str) -> None:
    # Swapped into place so a crash mid-write can't truncate the user's notes.
    path = _note_path(recording_id)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8", newline="")
    tmp.replace(path)


def load_note(recording_id: str) -> str:
    path = _note_path(recording_id)
    return path.read_bytes().decode("utf-8") if path.exists() else ""


def delete_recording(recording_id: str) -> None:
    with _meta_lock:
        _meta_path(recording_id).unlink(missing_ok=True)
    _note_path(recording_id).unlink(missing_ok=True)
    (RECORDINGS_DIR / f"{recording_id}.wav").unlink(missing_ok=True)
    (RECORDINGS_DIR / f"{recording_id}.mic.wav").unlink(missing_ok=True)
    (RECORDINGS_DIR / f"{recording_id}.speaker.wav").unlink(missing_ok=True)
    (RECORDINGS_DIR / f"{recording_id}.mic.tmp.wav").unlink(missing_ok=True)
    (RECORDINGS_DIR / f"{recording_id}.speaker.tmp.wav").unlink(missing_ok=True)
