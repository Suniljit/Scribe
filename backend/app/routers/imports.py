import errno
import uuid
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from app import media_import, storage
from app.config import RECORDINGS_DIR
from app.models import RecordingMeta, RecordingStatus, default_name
from app.transcription import start_transcription

router = APIRouter(prefix="/api/recordings", tags=["imports"])

_CONTENT_TYPE = "application/octet-stream"


@router.post("/import", response_model=RecordingMeta)
async def import_file(
    request: Request, filename: str, modified_ms: float | None = None
) -> RecordingMeta:
    """Makes a meeting from an audio or video file, sent as the request body,
    and starts transcribing it."""
    # A browser lets any website send other types here without asking first.
    if request.headers.get("content-type") != _CONTENT_TYPE:
        raise HTTPException(status_code=415, detail=f"Send the file as {_CONTENT_TYPE}")
    recording_id = uuid.uuid4().hex[:12]
    upload = media_import.upload_path(recording_id)
    try:
        with upload.open("wb") as out:
            async for chunk in request.stream():
                await run_in_threadpool(out.write, chunk)
        return await run_in_threadpool(
            _create_meeting, recording_id, upload, filename, modified_ms
        )
    except media_import.UnusableFile as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        if exc.errno != errno.ENOSPC:
            raise
        raise HTTPException(
            status_code=507, detail="There isn't enough disk space for this file."
        ) from exc
    finally:
        upload.unlink(missing_ok=True)


def _create_meeting(
    recording_id: str, upload: Path, filename: str, modified_ms: float | None
) -> RecordingMeta:
    audio_path = RECORDINGS_DIR / f"{recording_id}.flac"
    duration, recorded_at = media_import.extract_audio(upload, audio_path)
    created_at = media_import.choose_date(
        recorded_at, _from_milliseconds(modified_ms)
    ).isoformat()
    meta = RecordingMeta(
        id=recording_id,
        name=PurePosixPath(filename).stem.strip() or default_name(created_at),
        # So that a summary can give it a better name than the file's.
        named_by="default",
        created_at=created_at,
        imported_at=datetime.now(UTC).isoformat(),
        status=RecordingStatus.STOPPED,
        duration_seconds=duration,
        audio_path=str(audio_path),
        needs_finish_up=True,
    )
    storage.save_meta(meta)
    start_transcription(recording_id, str(audio_path))
    return meta


def _from_milliseconds(value: float | None) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(value / 1000, UTC)
    except (ValueError, OverflowError, OSError):
        return None
