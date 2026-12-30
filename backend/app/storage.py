import os
import threading
from pathlib import Path

from app.config import RECORDINGS_DIR
from app.models import RecordingMeta


def _meta_path(recording_id: str) -> Path:
    return RECORDINGS_DIR / f"{recording_id}.meta.json"


def save_meta(meta: RecordingMeta) -> None:
    # Swapped into place, as one half-written file would break the whole list.
    path = _meta_path(meta.id)
    tmp = path.with_name(f"{path.name}.{threading.get_ident()}.tmp")
    tmp.write_text(meta.model_dump_json(indent=2))
    tmp.replace(path)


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
    _meta_path(recording_id).unlink(missing_ok=True)
    _note_path(recording_id).unlink(missing_ok=True)
    (RECORDINGS_DIR / f"{recording_id}.wav").unlink(missing_ok=True)
    (RECORDINGS_DIR / f"{recording_id}.mic.wav").unlink(missing_ok=True)
    (RECORDINGS_DIR / f"{recording_id}.speaker.wav").unlink(missing_ok=True)
    (RECORDINGS_DIR / f"{recording_id}.mic.tmp.wav").unlink(missing_ok=True)
    (RECORDINGS_DIR / f"{recording_id}.speaker.tmp.wav").unlink(missing_ok=True)
