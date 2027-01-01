from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app import audio_files, storage, todos, voice_memory
from app.exports import MEDIA_TYPES, TranscriptFormat, export_transcript
from app.models import (
    LineEditRequest,
    LinesMoveRequest,
    ReplaceWordsRequest,
    SpeakerRenameRequest,
    TranscriptionStatus,
    TranscriptJob,
    TranscriptResult,
)
from app.summarization import keeping_names
from app.transcription import (
    LineChanged,
    edit_line,
    get_job,
    get_result,
    move_lines,
    rename_speaker,
    replace_words,
    start_transcription,
)

router = APIRouter(
    prefix="/api/recordings/{recording_id}/transcript", tags=["transcripts"]
)


@router.post("", response_model=TranscriptJob)
def transcribe(recording_id: str) -> TranscriptJob:
    # So the audio can't be deleted or converted between these two steps.
    with audio_files.lock:
        meta = storage.load_meta(recording_id)
        if meta is None or not meta.audio_path:
            raise HTTPException(status_code=404, detail="Recording audio not found")
        return start_transcription(
            recording_id,
            meta.audio_path,
            mic_audio_path=meta.mic_audio_path,
            speaker_audio_path=meta.speaker_audio_path,
            drift_offsets=meta.drift_offsets,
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
    todos.rename_owner(recording_id, body.old_label, body.new_name)
    return result


@router.patch("/lines/{index}", response_model=TranscriptResult)
def edit_transcript_line(
    recording_id: str, index: int, body: LineEditRequest
) -> TranscriptResult:
    _refuse_while_transcribing(recording_id)
    try:
        with keeping_names(recording_id):
            result = edit_line(
                recording_id, index, body.expected, body.text, body.speaker
            )
    except LineChanged as exc:
        raise HTTPException(
            status_code=409,
            detail="This line changed since you opened it. Reopen the meeting.",
        ) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Transcript not found")
    if body.speaker is not None and body.speaker != body.expected.speaker:
        _voices_moved(recording_id, body.speaker)
    return result


@router.patch("/lines", response_model=TranscriptResult)
def move_transcript_lines(
    recording_id: str, body: LinesMoveRequest
) -> TranscriptResult:
    _refuse_while_transcribing(recording_id)
    try:
        with keeping_names(recording_id):
            result = move_lines(
                recording_id,
                [(line.index, line.expected) for line in body.lines],
                body.speaker,
            )
    except LineChanged as exc:
        raise HTTPException(
            status_code=409,
            detail="A line changed since you selected it. Reopen the meeting.",
        ) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Transcript not found")
    if any(line.expected.speaker != body.speaker for line in body.lines):
        _voices_moved(recording_id, body.speaker)
    return result


@router.patch("/words", response_model=TranscriptResult)
def replace_transcript_words(
    recording_id: str, body: ReplaceWordsRequest
) -> TranscriptResult:
    _refuse_while_transcribing(recording_id)
    with keeping_names(recording_id):
        result = replace_words(recording_id, body.find, body.replace)
    if result is None:
        raise HTTPException(status_code=404, detail="Transcript not found")
    return result


def _refuse_while_transcribing(recording_id: str) -> None:
    # A transcription saves over the transcript when it finishes.
    if get_job(recording_id).status in (
        TranscriptionStatus.QUEUED,
        TranscriptionStatus.RUNNING,
    ):
        raise HTTPException(
            status_code=409, detail="Wait for the transcript to finish first."
        )


def _voices_moved(recording_id: str, speaker: str) -> None:
    # The voices heard in this meeting changed, maybe to a newly typed name.
    voice_memory.refresh(recording_id)
    voice_memory.remember(recording_id, [speaker])
