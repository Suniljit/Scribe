from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app import audio_files, disk_usage, storage

router = APIRouter(prefix="/api/storage", tags=["storage"])


class Model(BaseModel):
    id: str
    name: str
    detail: str
    size: int


class Audio(BaseModel):
    size: int
    # Recordings that still have audio.
    recordings: int
    # The part that can be deleted: audio of transcribed recordings.
    deletable_size: int
    deletable_recordings: int


class Usage(BaseModel):
    models: list[Model]
    audio: Audio
    # Everything else in the data folder: transcripts, summaries, notes, voices.
    other_size: int


@router.get("", response_model=Usage)
def usage() -> Usage:
    with_audio = [meta for meta in storage.list_meta() if meta.audio_path]
    deletable = [meta for meta in with_audio if audio_files.can_delete(meta)]
    audio_size = disk_usage.audio_bytes()
    return Usage(
        models=[
            Model(id=m.id, name=m.name, detail=m.detail, size=m.size)
            for m in disk_usage.models()
        ],
        audio=Audio(
            size=audio_size,
            recordings=len(with_audio),
            deletable_size=sum(disk_usage.audio_bytes(meta.id) for meta in deletable),
            deletable_recordings=len(deletable),
        ),
        other_size=max(0, disk_usage.data_bytes() - audio_size),
    )


@router.delete("/models/{model_id}", response_model=Usage)
def remove_model(model_id: str) -> Usage:
    try:
        disk_usage.remove_model(model_id)
    except disk_usage.Busy:
        raise HTTPException(
            409,
            "Scribe is recording, transcribing, summarizing or downloading. "
            "Try again when it has finished.",
        ) from None
    except OSError as exc:
        raise HTTPException(500, f"Couldn't remove it: {exc}") from exc
    return usage()


@router.delete("/audio", response_model=Usage)
def delete_all_audio() -> Usage:
    audio_files.delete_transcribed()
    return usage()
