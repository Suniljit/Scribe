"""Finishes recordings, including ones cut off by a crash or quit.

While recording, audio goes straight to temp files. They are deleted only once
the finished recording is saved, so a cut-off one can be finished at the next
launch."""

import fcntl
import logging
import threading
import time

from app import storage
from app.config import DATA_DIR
from app.models import RecordingMeta, RecordingStatus, TranscriptionStatus
from app.recorder import Recorder, has_unfinished_audio
from app.transcription import get_job, start_transcription

_log = logging.getLogger(__name__)
_LOCK_PATH = DATA_DIR / ".lock"
# Held for as long as this process runs.
_lock_file = None
_recovering: set[str] = set()


def recovering_ids() -> set[str]:
    return set(_recovering)


def finish_recording(recorder: Recorder, interrupted: bool = False) -> RecordingMeta:
    """Mixes down a recording's audio and saves it as stopped."""
    audio_path, duration = recorder.stop()
    # Read after the mixdown, which takes a while on a long recording, so that a
    # rename made in the meantime is kept.
    meta = storage.load_meta(recorder.recording_id)
    if meta is None:
        raise FileNotFoundError("Recording metadata not found")
    meta.status = RecordingStatus.STOPPED
    meta.interrupted = interrupted
    meta.duration_seconds = recorder.audio_seconds if interrupted else duration
    meta.audio_path = str(audio_path)
    meta.mic_audio_path = (
        str(recorder.mic_audio_path) if recorder.mic_audio_path else None
    )
    meta.speaker_audio_path = (
        str(recorder.speaker_audio_path) if recorder.speaker_audio_path else None
    )
    meta.drift_offsets = recorder.drift_offsets or None
    meta.bleed_detected = recorder.bleed_detected
    storage.save_meta(meta)
    recorder.delete_temp_files()
    return meta


def recover_in_background() -> threading.Thread:
    """Call at startup, before any new recording can start."""
    pending = [meta.id for meta in storage.list_meta() if _needs_recovery(meta)]
    thread = threading.Thread(target=_recover, args=(pending,), daemon=True)
    thread.start()
    return thread


def _needs_recovery(meta: RecordingMeta) -> bool:
    if meta.status != RecordingStatus.STOPPED:
        return True
    # An earlier recovery failed, for example because the disk was full.
    return meta.audio_path is None and has_unfinished_audio(meta.id)


def _recover(pending: list[str]) -> None:
    _wait_for_other_backend()
    metas = [m for m in map(storage.load_meta, pending) if m and _needs_recovery(m)]
    _recovering.update(m.id for m in metas)
    for meta in metas:
        meta.status = RecordingStatus.RECOVERING
        storage.save_meta(meta)
    recovered = [meta for m in metas if (meta := _recover_one(m))]

    # One at a time, because each transcription needs a lot of memory.
    for meta in recovered:
        if meta.live_transcription and meta.duration_seconds:
            _transcribe(meta)


def _wait_for_other_backend() -> None:
    """A backend left over from a crash of the app may still be recording. It
    keeps this lock until it exits."""
    global _lock_file
    _lock_file = _LOCK_PATH.open("w")
    fcntl.flock(_lock_file, fcntl.LOCK_EX)


def _recover_one(meta: RecordingMeta) -> RecordingMeta | None:
    recorder = Recorder(
        meta.id,
        meta.mic_device_index,
        meta.speaker_device_index,
        capture_source=meta.capture_source,
    )
    recorder.speaker_start_offset_ms = meta.speaker_start_offset_ms
    try:
        return finish_recording(recorder, interrupted=True)
    except Exception:  # noqa: BLE001
        _log.exception("Could not recover recording %s", meta.id)
        # Not left as recovering, so that it can be deleted.
        current = storage.load_meta(meta.id)
        if current is not None:
            current.status = RecordingStatus.STOPPED
            current.interrupted = True
            storage.save_meta(current)
        return None
    finally:
        _recovering.discard(meta.id)


def _transcribe(meta: RecordingMeta) -> None:
    # It may have been deleted while an earlier one was being transcribed.
    if storage.load_meta(meta.id) is None or meta.audio_path is None:
        return
    if get_job(meta.id).status != TranscriptionStatus.NOT_STARTED:
        return
    start_transcription(
        meta.id,
        meta.audio_path,
        mic_audio_path=meta.mic_audio_path,
        speaker_audio_path=meta.speaker_audio_path,
        drift_offsets=meta.drift_offsets,
    )
    while get_job(meta.id).status in (
        TranscriptionStatus.QUEUED,
        TranscriptionStatus.RUNNING,
    ):
        time.sleep(1)
