import errno

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from app import backup, disk_usage, storage, voice_memory
from app.routers.recordings import active_recording_ids

router = APIRouter(prefix="/api/backup", tags=["backup"])

_CONTENT_TYPE = "application/octet-stream"
_BUSY = "A backup or restore is already running."


class Contents(BaseModel):
    """What a backup would hold."""

    meetings: int
    audio_size: int
    voices: int


class BackupRequest(BaseModel):
    audio: bool = True
    voices: bool = False


@router.get("", response_model=Contents)
def contents() -> Contents:
    return Contents(
        meetings=len(storage.list_meta()),
        audio_size=disk_usage.audio_bytes(),
        voices=len(voice_memory.saved_voices()),
    )


@router.post("", response_model=backup.BackupResult)
def back_up(req: BackupRequest) -> backup.BackupResult:
    try:
        return backup.back_up(req.audio, req.voices)
    except backup.Busy:
        raise HTTPException(409, _BUSY) from None
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            raise HTTPException(
                507, "There isn't enough disk space for the backup."
            ) from exc
        raise HTTPException(500, f"Couldn't save the backup: {exc}") from exc


@router.post("/restore", response_model=backup.RestoreResult)
async def restore(request: Request) -> backup.RestoreResult:
    """Adds the meetings of a backup file, sent as the request body."""
    # A browser lets any website send other types here without asking first.
    if request.headers.get("content-type") != _CONTENT_TYPE:
        raise HTTPException(415, f"Send the file as {_CONTENT_TYPE}")
    # The page reloads afterwards, which would cut off a recording in it.
    if active_recording_ids():
        raise HTTPException(409, "Stop the recording before restoring a backup.")
    upload = backup.upload_path()
    try:
        with upload.open("wb") as out:
            async for chunk in request.stream():
                await run_in_threadpool(out.write, chunk)
        return await run_in_threadpool(backup.restore, upload)
    except backup.UnusableBackup as exc:
        raise HTTPException(400, str(exc)) from exc
    except backup.Busy:
        raise HTTPException(409, _BUSY) from None
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            raise HTTPException(
                507,
                "There isn't enough disk space to restore this backup. Free some up "
                "and restore it again: nothing is added twice.",
            ) from exc
        raise HTTPException(500, f"Couldn't restore the backup: {exc}") from exc
    finally:
        upload.unlink(missing_ok=True)
