"""Keeps the saved audio small (ADR 0020).

Converts the WAV files of earlier versions to FLAC, which loses nothing, and
deletes audio the user no longer wants to keep."""

import logging
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import soundfile as sf

from app import library, storage, transcription, voice_memory
from app.models import RecordingMeta, RecordingStatus, TranscriptionStatus

_log = logging.getLogger(__name__)

# The option in Settings: delete audio after this many days. 0 or unset keeps it.
RETENTION_PREFERENCE = "audioRetentionDays"
_CHECK_EVERY_SECONDS = 60 * 60
_FIELDS = ("audio_path", "mic_audio_path", "speaker_audio_path")

# Held while audio files are replaced or deleted, and while a transcription that
# reads them is started.
lock = threading.Lock()
_wake = threading.Event()


class AudioInUse(Exception):
    """The audio is being transcribed."""


def maintain_in_background() -> threading.Thread:
    thread = threading.Thread(target=_maintain, daemon=True)
    thread.start()
    return thread


def check_now() -> None:
    """Call after the user changes how long audio is kept."""
    _wake.set()


def _maintain() -> None:
    while True:
        _wake.clear()
        try:
            # First, so that nothing is converted only to be deleted.
            delete_expired()
            compress_saved()
        except Exception:  # noqa: BLE001
            _log.exception("Couldn't tidy the saved audio")
        _wake.wait(_CHECK_EVERY_SECONDS)


def delete_audio(recording_id: str) -> RecordingMeta | None:
    """Deletes a finished recording's audio and keeps everything else."""
    # A voice named a moment ago is still being learned from this audio.
    voice_memory.wait()
    with lock:
        meta = storage.load_meta(recording_id)
        if meta is None or meta.status != RecordingStatus.STOPPED:
            return None
        if _transcribing(recording_id):
            raise AudioInUse
        # Forgotten first: a crash in between leaves files behind, not a meeting
        # that points at audio that is gone.
        updated = storage.update_meta(
            recording_id,
            audio_deleted_at=meta.audio_deleted_at or datetime.now(UTC).isoformat(),
            **dict.fromkeys(_FIELDS),
        )
        storage.delete_audio_files(recording_id)
        return updated


def delete_expired(now: datetime | None = None) -> list[str]:
    """Deletes audio older than the user chose to keep, once it is transcribed."""
    days = library.load_preferences().get(RETENTION_PREFERENCE)
    # Anything but a whole number of days keeps the audio.
    if type(days) is not int or days <= 0:
        return []
    return delete_transcribed((now or datetime.now(UTC)) - timedelta(days=days))


def delete_transcribed(before: datetime | None = None) -> list[str]:
    """Deletes the audio of every transcribed recording, or of those made before
    a time."""
    deleted = []
    for meta in storage.list_meta():
        if not can_delete(meta) or (
            before is not None
            # An old file just imported or restored hasn't been kept for long yet.
            and datetime.fromisoformat(
                meta.restored_at or meta.imported_at or meta.created_at
            )
            > before
        ):
            continue
        try:
            delete_audio(meta.id)
            deleted.append(meta.id)
        except (AudioInUse, OSError):
            _log.warning("Couldn't delete the audio of %s yet", meta.id, exc_info=True)
    return deleted


def can_delete(meta: RecordingMeta) -> bool:
    """Whether the meeting has audio it can do without."""
    # Without a transcript, the audio is all there is of the meeting.
    return (
        meta.audio_path is not None
        and meta.status == RecordingStatus.STOPPED
        and transcription.get_job(meta.id).status == TranscriptionStatus.DONE
        and transcription.get_result(meta.id) is not None
    )


def compress_saved() -> None:
    """Converts recordings saved as WAV. Safe to repeat after being cut off."""
    for listed in storage.list_meta():
        with lock:
            # Read again, as it may have changed or gone while others converted.
            meta = storage.load_meta(listed.id)
            if (
                meta is None
                or meta.status != RecordingStatus.STOPPED
                or _transcribing(meta.id)
            ):
                continue
            try:
                _compress(meta)
            except (OSError, sf.LibsndfileError):
                _log.warning("Couldn't compress %s", meta.id, exc_info=True)


def _transcribing(recording_id: str) -> bool:
    return transcription.get_job(recording_id).status in (
        TranscriptionStatus.QUEUED,
        TranscriptionStatus.RUNNING,
    )


def _compress(meta: RecordingMeta) -> None:
    for field in _FIELDS:
        saved = getattr(meta, field)
        if saved is None:
            continue
        flac = Path(saved).with_suffix(".flac")
        wav = flac.with_suffix(".wav")
        # Both exist if an earlier attempt was cut off before removing the WAV.
        if not wav.exists():
            continue
        if _convert(wav, flac):
            storage.update_meta(meta.id, **{field: str(flac)})
            wav.unlink()


def _convert(wav: Path, flac: Path) -> bool:
    """True once `flac` holds exactly the samples in `wav`."""
    # Scribe writes 16-bit; anything else would lose detail as 16-bit FLAC. A FLAC
    # with no samples can't be read back.
    info = sf.info(str(wav))
    if info.subtype != "PCM_16" or info.frames == 0:
        return False
    audio, rate = sf.read(str(wav), dtype="int16")
    tmp = flac.with_name(f"{flac.name}.tmp")
    try:
        sf.write(str(tmp), audio, rate, format="FLAC", subtype="PCM_16")
        copy, copy_rate = sf.read(str(tmp), dtype="int16")
        if copy_rate != rate or not np.array_equal(copy, audio):
            _log.warning("The compressed copy of %s differs, so it is kept", wav)
            return False
        tmp.replace(flac)
        return True
    finally:
        tmp.unlink(missing_ok=True)
