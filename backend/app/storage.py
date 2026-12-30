import logging
import os
from pathlib import Path

from pydantic import ValidationError

from app.config import RECORDINGS_DIR
from app.models import RecordingMeta

_log = logging.getLogger(__name__)


def _meta_path(recording_id: str) -> Path:
    return RECORDINGS_DIR / f"{recording_id}.meta.json"


def save_meta(meta: RecordingMeta) -> None:
    _meta_path(meta.id).write_text(meta.model_dump_json(indent=2))


def load_meta(recording_id: str) -> RecordingMeta | None:
    path = _meta_path(recording_id)
    if not path.exists():
        return None
    return _read_meta(path)


def list_meta() -> list[RecordingMeta]:
    metas = [_read_meta(p) for p in RECORDINGS_DIR.glob("*.meta.json")]
    return sorted(
        (m for m in metas if m is not None), key=lambda m: m.created_at, reverse=True
    )


def unreadable_ids() -> list[str]:
    return [
        path.name.removesuffix(".meta.json")
        for path in RECORDINGS_DIR.glob("*.meta.json")
        if _read_meta(path) is None
    ]


def _read_meta(path: Path) -> RecordingMeta | None:
    """None if the file is damaged, so one meeting can't take down the whole list."""
    try:
        meta = RecordingMeta.model_validate_json(path.read_bytes())
    except (OSError, ValidationError) as exc:
        _log.warning("Couldn't read %s: %s", path, exc)
        return None
    # Saved as full paths, which are wrong once the data folder is copied to
    # another Mac. The audio is always beside the details.
    for field in ("audio_path", "mic_audio_path", "speaker_audio_path"):
        if saved := getattr(meta, field):
            setattr(meta, field, str(path.parent / Path(saved).name))
    return meta


def replace_text(path: Path, text: str) -> None:
    """Swapped into place, so a crash mid-write can't leave half a file."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8", newline="")
    tmp.replace(path)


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
    replace_text(_note_path(recording_id), text)


def load_note(recording_id: str) -> str:
    path = _note_path(recording_id)
    return path.read_bytes().decode("utf-8") if path.exists() else ""


def delete_recording(recording_id: str) -> None:
    _meta_path(recording_id).unlink(missing_ok=True)
    _note_path(recording_id).unlink(missing_ok=True)
    (RECORDINGS_DIR / f"{recording_id}.wav").unlink(missing_ok=True)
    (RECORDINGS_DIR / f"{recording_id}.mic.wav").unlink(missing_ok=True)
    (RECORDINGS_DIR / f"{recording_id}.speaker.wav").unlink(missing_ok=True)
