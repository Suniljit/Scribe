import logging
import os
import threading
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.config import RECORDINGS_DIR
from app.models import RecordingMeta

_log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_SAME_MARK_SECONDS = 2.0

# Held while a recording's details are read, changed and saved, so a rename
# and another change made at the same time can't overwrite each other.
_meta_lock = threading.Lock()


def _meta_path(recording_id: str) -> Path:
    return RECORDINGS_DIR / f"{recording_id}.meta.json"


def save_meta(meta: RecordingMeta) -> None:
    # Swapped into place, since the recordings list can be read at any moment.
    replace_text(_meta_path(meta.id), meta.model_dump_json(indent=2))


def update_meta(recording_id: str, **changes: Any) -> RecordingMeta | None:
    with _meta_lock:
        meta = load_meta(recording_id)
        if meta is None:
            return None
        meta = meta.model_copy(update=changes)
        save_meta(meta)
        return meta


def add_mark(recording_id: str, at: float) -> tuple[float, list[float]] | None:
    """The saved mark and all marks. A second press just after another one
    returns the first, so a double press leaves one mark."""
    with _meta_lock:
        meta = load_meta(recording_id)
        if meta is None:
            return None
        for mark in meta.marks:
            if abs(mark - at) < _SAME_MARK_SECONDS:
                return mark, meta.marks
        meta.marks = sorted([*meta.marks, at])
        save_meta(meta)
        return at, meta.marks


def delete_mark(recording_id: str, at: float) -> RecordingMeta | None:
    with _meta_lock:
        meta = load_meta(recording_id)
        if meta is not None:
            meta.marks = [mark for mark in meta.marks if mark != at]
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


def read_model(path: Path, model: type[T]) -> T | None:
    """None if the file is damaged, so one meeting can't take down a whole list."""
    try:
        return model.model_validate_json(path.read_bytes())
    except (OSError, ValidationError) as exc:
        _log.warning("Couldn't read %s: %s", path, exc)
        return None


def _read_meta(path: Path) -> RecordingMeta | None:
    meta = read_model(path, RecordingMeta)
    if meta is None:
        return None
    # Saved as full paths, which are wrong once the data folder is copied to
    # another Mac. The audio is always beside the details.
    for field in ("audio_path", "mic_audio_path", "speaker_audio_path"):
        if saved := getattr(meta, field):
            setattr(meta, field, str(path.parent / Path(saved).name))
    return meta


def replace_text(path: Path, text: str) -> None:
    """Swapped into place, so a crash mid-write can't leave half a file."""
    # Named after the thread, as two can save the same file at once.
    tmp = path.with_name(f"{path.name}.{threading.get_ident()}.tmp")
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
    with _meta_lock:
        _meta_path(recording_id).unlink(missing_ok=True)
    _note_path(recording_id).unlink(missing_ok=True)
    delete_audio_files(recording_id)
    # Holds the transcript if a cut didn't finish.
    (RECORDINGS_DIR / f"{recording_id}.trim.json").unlink(missing_ok=True)


def delete_audio_files(recording_id: str) -> None:
    # WAV is what earlier versions saved. The temp files go too, or a launch
    # after a badly timed crash could rebuild the audio from them.
    for track in ("", ".mic", ".speaker"):
        # The last three are left behind by a cut that didn't finish.
        for suffix in (".flac", ".wav", ".flac.tmp", ".flac.trim.tmp", ".wav.trim.tmp"):
            (RECORDINGS_DIR / f"{recording_id}{track}{suffix}").unlink(missing_ok=True)
    for track in ("mic", "speaker"):
        (RECORDINGS_DIR / f"{recording_id}.{track}.tmp.wav").unlink(missing_ok=True)
