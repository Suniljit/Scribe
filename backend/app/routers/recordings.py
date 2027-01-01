import threading
import uuid
from datetime import UTC, datetime

import numpy as np
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from app import audio_files, storage, trim
from app.data_format import delete_from_backups
from app.errors import LLMError
from app.live import LiveTranscriber
from app.models import (
    ConfirmTrimRequest,
    LiveTranscript,
    ManualNote,
    Mark,
    Recap,
    RecordingListItem,
    RecordingMeta,
    RecordingStatus,
    RenameRecordingRequest,
    SpeakerRenameRequest,
    StartRecordingRequest,
    TrackOffsetRequest,
    TrimRequest,
    default_name,
)
from app.recap import recap
from app.recorder import Recorder
from app.recovery import finish_recording, recovering_ids
from app.summarization import delete_summary, get_overview
from app.todos import delete_todos
from app.transcription import (
    create_live_transcriber,
    delete_job,
    finish_live_transcription,
    merge_live_segments,
)

router = APIRouter(prefix="/api/recordings", tags=["recordings"])

_active_recorders: dict[str, Recorder] = {}
_finish_lock = threading.Lock()
# How long after the page stops sending audio to wait for its stop request
# before treating the page as gone, for example because it was reloaded.
_ABANDONED_SECONDS = 10.0


def active_recording_ids() -> set[str]:
    return set(_active_recorders)


@router.get("", response_model=list[RecordingListItem])
def list_recordings() -> list[RecordingListItem]:
    return [
        RecordingListItem(**meta.model_dump(), overview=get_overview(meta.id))
        for meta in storage.list_meta()
    ]


@router.post("/start", response_model=RecordingMeta)
def start_recording(req: StartRecordingRequest) -> RecordingMeta:
    recording_id = uuid.uuid4().hex[:12]
    recorder = Recorder(
        recording_id,
        req.mic_device_index,
        req.speaker_device_index,
        capture_source=req.capture_source,
        live=create_live_transcriber() if req.live_transcription else None,
    )
    try:
        recorder.start()
    except Exception as exc:
        raise HTTPException(
            status_code=400, detail=f"Failed to start recording: {exc}"
        ) from exc

    if recorder.live is not None:
        recorder.live.start()
    _active_recorders[recording_id] = recorder
    created_at = datetime.now(UTC).isoformat()
    meta = RecordingMeta(
        id=recording_id,
        name=req.name or default_name(created_at),
        named_by="user" if req.name else "default",
        created_at=created_at,
        status=RecordingStatus.RECORDING,
        mic_device_index=req.mic_device_index,
        speaker_device_index=req.speaker_device_index,
        capture_source=req.capture_source,
        live_transcription=req.live_transcription,
    )
    storage.save_meta(meta)
    return meta


@router.post("/{recording_id}/track-offset", response_model=RecordingMeta)
def set_track_start_offset(recording_id: str, req: TrackOffsetRequest) -> RecordingMeta:
    """Records how much later (ms) the speaker track's browser-push capture
    pipeline became ready relative to the mic track's, so `Recorder.stop()`
    can pad the lagging track with leading silence and align both tracks'
    timelines (see frontend/src/lib/capture.ts, ADR 0007)."""
    recorder = _active_recorders.get(recording_id)
    if recorder is None:
        raise HTTPException(status_code=404, detail="No active recording with that id")
    recorder.speaker_start_offset_ms = req.offset_ms

    # Also on disk, for recovery after a crash.
    meta = storage.update_meta(recording_id, speaker_start_offset_ms=req.offset_ms)
    if meta is None:
        raise HTTPException(status_code=404, detail="Recording metadata not found")
    return meta


@router.post("/{recording_id}/pause", response_model=RecordingMeta)
def pause_recording(recording_id: str) -> RecordingMeta:
    """Drops audio until the recording is resumed."""
    return _set_paused(recording_id, True)


@router.post("/{recording_id}/resume", response_model=RecordingMeta)
def resume_recording(recording_id: str) -> RecordingMeta:
    return _set_paused(recording_id, False)


def _set_paused(recording_id: str, paused: bool) -> RecordingMeta:
    # So that a recording being finished isn't marked as paused again.
    with _finish_lock:
        recorder = _active_recorders.get(recording_id)
        meta = storage.load_meta(recording_id) if recorder else None
        if recorder is None or meta is None:
            raise HTTPException(
                status_code=404, detail="No active recording with that id"
            )
        if paused:
            recorder.pause()
            paused_at = meta.paused_at or datetime.now(UTC).isoformat()
        else:
            recorder.resume()
            paused_at = None
        updated = storage.update_meta(
            recording_id,
            paused_at=paused_at,
            paused_seconds=recorder.paused_seconds,
        )
        assert updated is not None
        return updated


@router.post("/{recording_id}/marks", response_model=Mark)
def add_mark(recording_id: str) -> Mark:
    """Flags the present moment of a recording in progress."""
    recorder = _active_recorders.get(recording_id)
    position = recorder.position() if recorder else None
    if position is None:
        raise HTTPException(status_code=404, detail="No active recording with that id")
    saved = storage.add_mark(recording_id, round(position, 1))
    if saved is None:
        raise HTTPException(status_code=404, detail="Recording metadata not found")
    return Mark(at=saved[0], marks=saved[1])


@router.delete("/{recording_id}/marks", response_model=RecordingMeta)
def delete_mark(recording_id: str, at: float) -> RecordingMeta:
    meta = storage.delete_mark(recording_id, at)
    if meta is None:
        raise HTTPException(status_code=404, detail="Recording not found")
    return meta


@router.delete("/{recording_id}/finish-up", response_model=RecordingMeta)
def close_finish_up(recording_id: str) -> RecordingMeta:
    """The user is done with the meeting's "Finish up" strip."""
    meta = storage.update_meta(recording_id, needs_finish_up=False)
    if meta is None:
        raise HTTPException(status_code=404, detail="Recording not found")
    return meta


@router.websocket("/{recording_id}/stream")
async def stream_audio(websocket: WebSocket, recording_id: str, track: str) -> None:
    """Ingests raw mono float32 PCM chunks pushed from a browser/Electron-side
    capture (see frontend/src/lib/capture.ts), for recordings started with
    capture_source="browser-push". Replaces reading a CoreAudio loopback
    device for the speaker leg (ADR 0007)."""
    recorder = _active_recorders.get(recording_id)
    if (
        recorder is None
        or recorder.capture_source != "browser-push"
        or track not in ("mic", "speaker")
    ):
        await websocket.close(code=4404)
        return

    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_bytes()
            samples = np.frombuffer(data, dtype=np.float32)
            recorder.write_chunk(track, samples)
    except WebSocketDisconnect:
        pass
    finally:
        if track == "mic":
            timer = threading.Timer(
                _ABANDONED_SECONDS, _finish_if_abandoned, [recording_id]
            )
            timer.daemon = True
            timer.start()


@router.post("/{recording_id}/stop", response_model=RecordingMeta)
def stop_recording(recording_id: str) -> RecordingMeta:
    meta = _finish(recording_id)
    if meta is None:
        raise HTTPException(status_code=404, detail="No active recording with that id")
    return meta


def _finish(recording_id: str, interrupted: bool = False) -> RecordingMeta | None:
    # A second request waits for the first and then gets the same result.
    with _finish_lock:
        recorder = _active_recorders.get(recording_id)
        if recorder is None:
            meta = storage.load_meta(recording_id)
            stopped = meta is not None and meta.status == RecordingStatus.STOPPED
            return meta if stopped else None
        try:
            meta = finish_recording(recorder, interrupted)
        finally:
            # Only now, so that it can't be deleted while being finished.
            _active_recorders.pop(recording_id, None)
        if recorder.live is not None:
            finish_live_transcription(
                meta, recorder.live, recorder.speaker_start_offset_ms
            )
        return meta


def _finish_if_abandoned(recording_id: str) -> None:
    if recording_id in _active_recorders:
        _finish(recording_id, interrupted=True)


def _live_recorder(recording_id: str) -> tuple[Recorder, LiveTranscriber]:
    recorder = _active_recorders.get(recording_id)
    if recorder is None or recorder.live is None:
        raise HTTPException(
            status_code=404, detail="No live transcription for this recording"
        )
    return recorder, recorder.live


@router.patch("/{recording_id}/live-transcript/speakers", response_model=LiveTranscript)
def rename_live_speaker(
    recording_id: str, body: SpeakerRenameRequest
) -> LiveTranscript:
    _, live = _live_recorder(recording_id)
    if not live.rename_speaker(body.old_label, body.new_name):
        raise HTTPException(status_code=404, detail="Speaker not found")
    return get_live_transcript(recording_id)


@router.get("/{recording_id}/live-transcript", response_model=LiveTranscript)
def get_live_transcript(recording_id: str) -> LiveTranscript:
    recorder, live = _live_recorder(recording_id)
    return live.snapshot(
        merge_live_segments(
            live.segments("mic"),
            live.segments("speaker"),
            recorder.speaker_start_offset_ms,
        )
    )


@router.post("/{recording_id}/recap", response_model=Recap)
def recap_recording(recording_id: str) -> Recap:
    """Sums up what was just said in a recording in progress."""
    try:
        return recap(get_live_transcript(recording_id).segments)
    except LLMError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/{recording_id}", response_model=RecordingMeta)
def get_recording(recording_id: str) -> RecordingMeta:
    meta = storage.load_meta(recording_id)
    if meta is None:
        raise HTTPException(status_code=404, detail="Recording not found")
    return meta


@router.get("/{recording_id}/audio")
def get_recording_audio(recording_id: str) -> FileResponse:
    meta = storage.load_meta(recording_id)
    if meta is None or not meta.audio_path:
        raise HTTPException(status_code=404, detail="Recording audio not found")
    is_flac = meta.audio_path.endswith(".flac")
    return FileResponse(
        meta.audio_path,
        media_type="audio/flac" if is_flac else "audio/wav",
        # So that no copy of audio that is later cut or deleted stays behind.
        headers={"Cache-Control": "no-store"},
    )


@router.delete("/{recording_id}/audio", response_model=RecordingMeta)
def delete_recording_audio(recording_id: str) -> RecordingMeta:
    """Deletes only the audio, keeping the transcript, summary and notes."""
    if recording_id in active_recording_ids() | recovering_ids():
        raise HTTPException(
            status_code=400, detail="Cannot delete a recording in progress"
        )
    try:
        meta = audio_files.delete_audio(recording_id)
    except audio_files.AudioInUse as exc:
        raise HTTPException(
            status_code=409, detail="Wait for the transcript to finish first."
        ) from exc
    if meta is None:
        raise HTTPException(status_code=404, detail="Recording not found")
    return meta


@router.post("/{recording_id}/trim/plan", response_model=trim.TrimPlan)
def plan_trim(recording_id: str, req: TrimRequest) -> trim.TrimPlan:
    """What cutting would remove. Changes nothing."""
    try:
        return trim.plan(recording_id, req.first_line, req.last_line)
    except trim.TrimRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{recording_id}/trim", response_model=RecordingMeta)
def trim_recording(recording_id: str, req: ConfirmTrimRequest) -> RecordingMeta:
    """Cuts the start or end off a meeting. This can't be undone."""
    try:
        return trim.trim(recording_id, req.first_line, req.last_line, req.version)
    except trim.TrimRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.patch("/{recording_id}", response_model=RecordingMeta)
def rename_recording(recording_id: str, req: RenameRecordingRequest) -> RecordingMeta:
    meta = storage.rename(recording_id, req.name)
    if meta is None:
        raise HTTPException(status_code=404, detail="Recording not found")
    return meta


@router.get("/{recording_id}/notes", response_model=ManualNote)
def get_note(recording_id: str) -> ManualNote:
    if storage.load_meta(recording_id) is None:
        raise HTTPException(status_code=404, detail="Recording not found")
    return ManualNote(text=storage.load_note(recording_id))


@router.put("/{recording_id}/notes", response_model=ManualNote)
def save_note(recording_id: str, req: ManualNote) -> ManualNote:
    """Saves what the user typed about a meeting. Allowed at any time,
    including while the recording is still running."""
    if storage.load_meta(recording_id) is None:
        raise HTTPException(status_code=404, detail="Recording not found")
    storage.save_note(recording_id, req.text)
    return req


@router.delete("/{recording_id}")
def delete_recording(recording_id: str) -> dict:
    if recording_id in active_recording_ids() | recovering_ids():
        raise HTTPException(
            status_code=400, detail="Cannot delete a recording in progress"
        )
    with audio_files.lock:
        storage.delete_recording(recording_id)
    delete_job(recording_id)
    delete_summary(recording_id)
    delete_from_backups(recording_id)
    delete_todos(recording_id)
    return {"deleted": recording_id}
