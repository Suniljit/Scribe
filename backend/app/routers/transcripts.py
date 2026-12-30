from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app import storage, voice_memory
from app.exports import MEDIA_TYPES, TranscriptFormat, export_transcript
from app.models import (
    SpeakerRenameRequest,
    TranscribeRequest,
    TranscriptJob,
    TranscriptResult,
)
from app.transcription import (
    get_job,
    get_result,
    rename_speaker,
    start_transcription,
)

router = APIRouter(
    prefix="/api/recordings/{recording_id}/transcript", tags=["transcripts"]
)


@router.post("", response_model=TranscriptJob)
def transcribe(
    recording_id: str, body: TranscribeRequest | None = None
) -> TranscriptJob:
    meta = storage.load_meta(recording_id)
    if meta is None or not meta.audio_path:
        raise HTTPException(status_code=404, detail="Recording audio not found")
    return start_transcription(
        recording_id,
        meta.audio_path,
        mic_audio_path=meta.mic_audio_path,
        speaker_audio_path=meta.speaker_audio_path,
        drift_offsets=meta.drift_offsets,
        model=body.model if body else None,
    )


@router.get("/status", response_model=TranscriptJob)
def transcript_status(recording_id: str) -> TranscriptJob:
    return get_job(recording_id)


@router.get("", response_model=TranscriptResult)
def get_transcript(recording_id: str) -> TranscriptResult:
    result = get_result(recording_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Transcript not found")
    return result


@router.get("/download")
def download_transcript(recording_id: str, format: TranscriptFormat) -> Response:
    meta = storage.load_meta(recording_id)
    result = get_result(recording_id)
    if meta is None or result is None:
        raise HTTPException(status_code=404, detail="Transcript not found")
    return Response(
        content=export_transcript(meta, result, format),
        media_type=MEDIA_TYPES[format],
    )


@router.patch("/speakers", response_model=TranscriptResult)
def rename_transcript_speaker(
    recording_id: str, body: SpeakerRenameRequest
) -> TranscriptResult:
    result = rename_speaker(recording_id, body.old_label, body.new_name)
    if result is None:
        raise HTTPException(status_code=404, detail="Transcript not found")
    voice_memory.rename(recording_id, body.old_label, body.new_name)
    return result
