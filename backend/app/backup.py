"""Saves every meeting to one zip file, and adds such a file's meetings to the ones
on this Mac (ADR 0026).

Restoring only adds: a meeting or setting that is already here stays as it is.
API keys are in none of it."""

import logging
import re
import shutil
import threading
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from pydantic import BaseModel, ValidationError

from app import (
    audio_files,
    data_format,
    library,
    storage,
    template_store,
    trim,
    updates,
    voice_memory,
)
from app.config import (
    DATA_DIR,
    RECORDINGS_DIR,
    SUMMARIES_DIR,
    TODOS_DIR,
    TRANSCRIPTS_DIR,
)
from app.models import RecordingMeta, RecordingStatus

_log = logging.getLogger(__name__)

_MANIFEST = "scribe-backup.json"
_AUDIO_FIELDS = ("audio_path", "mic_audio_path", "speaker_audio_path")
# Options that belong to one Mac. Its audio devices have their own numbers, and
# bringing over automatic deletion could delete audio nobody asked it to.
_LOCAL_PREFERENCES = {
    "defaultMicIndex",
    "defaultSpeakerIndex",
    "setupGuideDone",
    audio_files.RETENTION_PREFERENCE,
}
_MEETING = re.compile(r"recordings/([0-9A-Za-z_-]+)\.meta\.json")

# One backup or restore at a time.
_lock = threading.Lock()


class Manifest(BaseModel):
    format: int
    created_at: str
    version: str | None = None
    includes_audio: bool
    includes_voices: bool


class BackupResult(BaseModel):
    path: str
    size: int
    meetings: int
    # Still recording, or with details that can't be read.
    left_out: int


class RestoreResult(BaseModel):
    added: int
    # Already on this Mac, so left as they are.
    already_here: int
    # Meetings here that got their audio from a backup that has it.
    audio_added: int
    unreadable: int


class Busy(Exception):
    """A backup or restore is already running."""


class UnusableBackup(Exception):
    """The message says why, for the user."""


def downloads_dir() -> Path:
    return Path.home() / "Downloads"


def _data_dirs() -> dict[str, Path]:
    """Where each folder of the zip goes."""
    return {
        "recordings": RECORDINGS_DIR,
        "transcripts": TRANSCRIPTS_DIR,
        "summaries": SUMMARIES_DIR,
        "todos": TODOS_DIR,
    }


def _details(recording_id: str) -> list[str]:
    """A meeting's files besides its audio. The one that lists the meeting is last,
    so a meeting only appears once everything else of it is in place."""
    return [
        f"recordings/{recording_id}.notes.md",
        f"transcripts/{recording_id}.json",
        f"summaries/{recording_id}.json",
        f"todos/{recording_id}.json",
        f"recordings/{recording_id}.meta.json",
    ]


def _audio_name(recording_id: str, field: str, suffix: str) -> str:
    track = {"audio_path": "", "mic_audio_path": ".mic"}.get(field, ".speaker")
    return f"recordings/{recording_id}{track}{suffix}"


def _path_of(name: str) -> Path:
    folder, file = name.split("/")
    return _data_dirs()[folder] / file


# Backing up


def back_up(include_audio: bool, include_voices: bool) -> BackupResult:
    if not _lock.acquire(blocking=False):
        raise Busy
    try:
        return _back_up(include_audio, include_voices)
    finally:
        _lock.release()


def _back_up(include_audio: bool, include_voices: bool) -> BackupResult:
    now = datetime.now().astimezone()
    folder = downloads_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"Scribe backup {now:%Y-%m-%d %H%M%S}.zip"
    partial = target.with_name(f"{target.name}.part")
    meetings = 0
    left_out = len(storage.unreadable_ids())
    try:
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as archive:
            for listed in storage.list_meta():
                if listed.status != RecordingStatus.STOPPED:
                    left_out += 1
                elif _add_meeting(archive, listed.id, include_audio):
                    meetings += 1
                else:
                    left_out += 1
            for name in (
                "projects.json",
                "preferences.json",
                "vocabulary.json",
                "summary-templates.json",
                *(["voices.json"] if include_voices else []),
            ):
                if (DATA_DIR / name).exists():
                    archive.write(DATA_DIR / name, name)
            manifest = Manifest(
                format=len(data_format.MIGRATIONS) + 1,
                created_at=now.isoformat(),
                version=updates.VERSION,
                includes_audio=include_audio,
                includes_voices=include_voices,
            )
            archive.writestr(_MANIFEST, manifest.model_dump_json(indent=2))
        # It holds private conversations, and maybe voiceprints.
        partial.chmod(0o600)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    return BackupResult(
        path=str(target),
        size=target.stat().st_size,
        meetings=meetings,
        left_out=left_out,
    )


def _add_meeting(
    archive: zipfile.ZipFile, recording_id: str, include_audio: bool
) -> bool:
    # Held so that the audio isn't compressed or deleted while it is copied.
    with audio_files.lock:
        meta = storage.load_meta(recording_id)
        # Half cut, so it could still hold what the user removed.
        if meta is None or trim.is_unfinished(recording_id):
            return False
        for name in _details(recording_id):
            if _path_of(name).exists():
                archive.write(_path_of(name), name)
        if include_audio:
            for field in _AUDIO_FIELDS:
                saved = getattr(meta, field)
                if saved and Path(saved).exists():
                    name = _audio_name(recording_id, field, Path(saved).suffix)
                    # Already compressed.
                    archive.write(saved, name, compress_type=zipfile.ZIP_STORED)
    return True


# Restoring


def restore(upload: Path) -> RestoreResult:
    if not _lock.acquire(blocking=False):
        raise Busy
    staging = DATA_DIR / "restore.tmp"
    try:
        shutil.rmtree(staging, ignore_errors=True)
        with zipfile.ZipFile(upload) as archive:
            _unpack_details(archive, staging)
            return _merge(archive, staging)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError) as exc:
        raise UnusableBackup(
            "This file isn't a Scribe backup, or it is damaged."
        ) from exc
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        _lock.release()


def upload_path() -> Path:
    return DATA_DIR / f"restore-{uuid.uuid4().hex}.zip.tmp"


def delete_leftovers() -> None:
    """Removes what a quit or crash during a restore left behind."""
    shutil.rmtree(DATA_DIR / "restore.tmp", ignore_errors=True)
    for path in DATA_DIR.glob("restore-*.zip.tmp"):
        path.unlink(missing_ok=True)


def _unpack_details(archive: zipfile.ZipFile, staging: Path) -> None:
    """Puts everything but the audio in `staging`, in this version's format."""
    try:
        manifest = Manifest.model_validate_json(archive.read(_MANIFEST))
    except (KeyError, ValidationError) as exc:
        raise UnusableBackup("This file isn't a Scribe backup.") from exc
    current = len(data_format.MIGRATIONS) + 1
    if manifest.format > current:
        raise UnusableBackup(
            "This backup was made by a newer version of Scribe. "
            "Install the latest version to restore it."
        )
    for name in archive.namelist():
        path = PurePosixPath(name)
        # Only names Scribe writes, so nothing can land outside `staging`.
        if path.suffix not in (".json", ".md") or not (
            len(path.parts) == 1
            or (len(path.parts) == 2 and path.parts[0] in _data_dirs())
        ):
            continue
        if ".." in path.parts or path.is_absolute() or "\\" in name:
            continue
        target = staging / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(archive.read(name))
    for migrate in data_format.MIGRATIONS[manifest.format - 1 :]:
        migrate(staging)


def _merge(archive: zipfile.ZipFile, staging: Path) -> RestoreResult:
    result = RestoreResult(added=0, already_here=0, audio_added=0, unreadable=0)
    new: dict[str, RecordingMeta] = {}
    here: dict[str, RecordingMeta] = {}
    for path in sorted(staging.glob("recordings/*.meta.json")):
        match = _MEETING.fullmatch(f"recordings/{path.name}")
        meta = storage.read_model(path, RecordingMeta)
        if match is None or meta is None or meta.id != match.group(1):
            result.unreadable += 1
        elif (RECORDINGS_DIR / path.name).exists():
            here[meta.id] = meta
        else:
            new[meta.id] = meta

    # Before the meetings, so that a restore cut off midway and run again still
    # leaves each one in its project.
    _merge_projects(staging, set(new))
    members = set(archive.namelist())
    now = datetime.now(UTC).isoformat()

    for recording_id, meta in new.items():
        audio = _restore_audio(archive, members, meta)
        # Saved paths are from the other Mac.
        for field in _AUDIO_FIELDS:
            setattr(meta, field, audio.get(field))
        had_audio = meta.audio_deleted_at is None
        meta.audio_left_out = had_audio and "audio_path" not in audio
        if meta.audio_left_out:
            meta.audio_deleted_at = now
        # So automatic deletion counts from today, not from the meeting's date.
        meta.restored_at = now
        for name in _details(recording_id)[:-1]:
            target = _path_of(name)
            if (staging / name).exists():
                _copy(staging / name, target)
            else:
                target.unlink(missing_ok=True)
        storage.save_meta(meta)
        result.added += 1

    for recording_id, meta in here.items():
        result.already_here += 1
        with audio_files.lock:
            local = storage.load_meta(recording_id)
            if (
                local is None
                or not local.audio_left_out
                or _cut_differently(local, meta)
            ):
                continue
            audio = _restore_audio(archive, members, meta)
            if "audio_path" in audio:
                storage.update_meta(
                    recording_id,
                    audio_deleted_at=None,
                    audio_left_out=False,
                    restored_at=now,
                    **audio,
                )
                result.audio_added += 1

    # Again, in case the page saved its own list while the audio was copied.
    _merge_projects(staging, set(new))
    _merge_settings(staging)
    return result


def _restore_audio(
    archive: zipfile.ZipFile, members: set[str], meta: RecordingMeta
) -> dict[str, str]:
    """The audio the backup has of a meeting, saved here: field to path."""
    saved: dict[str, str] = {}
    for field in _AUDIO_FIELDS:
        for suffix in (".flac", ".wav"):
            name = _audio_name(meta.id, field, suffix)
            if name not in members:
                continue
            target = _path_of(name)
            partial = target.with_name(f"{target.name}.tmp")
            try:
                with archive.open(name) as source, partial.open("wb") as out:
                    shutil.copyfileobj(source, out, 1024 * 1024)
                partial.replace(target)
            finally:
                partial.unlink(missing_ok=True)
            saved[field] = str(target)
            break
    return saved


def _copy(source: Path, target: Path) -> None:
    partial = target.with_name(f"{target.name}.tmp")
    shutil.copyfile(source, partial)
    partial.replace(target)


def _read(staging: Path, name: str, model):
    path = staging / name
    return storage.read_model(path, model) if path.exists() else None


def _merge_projects(staging: Path, new_meetings: set[str]) -> None:
    if saved := _read(staging, "projects.json", library.Projects):
        library.add_projects(saved, new_meetings)


def _cut_differently(local: RecordingMeta, saved: RecordingMeta | None) -> bool:
    """Whether the meeting here was cut and the backup's copy isn't cut the same
    way, so what it has could hold what was removed."""
    if trim.is_unfinished(local.id):
        return True
    return local.trimmed_at is not None and (
        saved is None or saved.trimmed_at != local.trimmed_at
    )


def _cut_here(staging: Path) -> set[str]:
    return {
        meta.id
        for meta in storage.list_meta()
        if _cut_differently(
            meta, _read(staging, f"recordings/{meta.id}.meta.json", RecordingMeta)
        )
    }


def _merge_settings(staging: Path) -> None:
    if preferences := _read(staging, "preferences.json", library.Preferences):
        library.add_preferences(
            {
                key: value
                for key, value in preferences.values.items()
                if key not in _LOCAL_PREFERENCES
            }
        )
    if vocabulary := _read(staging, "vocabulary.json", library.Vocabulary):
        library.save_vocabulary([*library.load_vocabulary(), *vocabulary.terms])
    if templates := _read(staging, "summary-templates.json", template_store.Saved):
        template_store.add_templates(templates.templates)
    if (staging / "voices.json").exists():
        voice_memory.add_saved(staging / "voices.json", skip=_cut_here(staging))
