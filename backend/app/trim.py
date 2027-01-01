"""Cuts the start or end off a meeting for good, such as private chat before or
after it (ADR 0027).

The audio and transcript are shortened, and everything made from the cut part is
deleted. The new files are written beside the old ones first, with a journal of
what is left to do, so a cut that a crash interrupts is finished at the next
launch instead of leaving the meeting half cut."""

import hashlib
import logging
import math
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import soundfile as sf
from pydantic import BaseModel

from app import audio_files, storage, transcription, voice_memory
from app.data_format import delete_from_backups
from app.models import (
    RecordingMeta,
    RecordingStatus,
    TranscriptionStatus,
    TranscriptResult,
    TranscriptSegment,
    default_name,
)
from app.summarization import delete_summary, get_summary, is_writing
from app.todos import delete_todos, meeting_todo_count

_log = logging.getLogger(__name__)

# Kept around the first and last lines, so their words aren't clipped.
_PAD_SECONDS = 0.2
_TMP = ".trim.tmp"
_AUDIO_FIELDS = ("audio_path", "mic_audio_path", "speaker_audio_path")
_BLOCK_FRAMES = 1 << 16


class TrimRefused(Exception):
    """The message says why, for the user."""


class TrimPlan(BaseModel):
    """What keeping these lines would remove."""

    first_line: int
    last_line: int
    # The part that is kept, in seconds of the recording as it is now.
    start: float
    end: float
    # The length of the recording as it is now.
    total: float
    # Indices of the lines that go. Can be more than the ones outside the
    # choice, where people talked over each other.
    removed_lines: list[int]
    removed_marks: int
    has_summary: bool
    todos: int
    # Of the transcript this was worked out from.
    version: str


class _Journal(BaseModel):
    """Everything left to do, in a form that is safe to do twice."""

    transcript: TranscriptResult
    duration_seconds: float
    marks: list[float]
    drift_offsets: list[tuple[float, float]] | None
    trimmed_at: str
    # File names in the recordings folder.
    audio: list[str]


def plan(recording_id: str, first_line: int, last_line: int) -> TrimPlan:
    meta, transcript = _check(recording_id)
    segments = transcript.segments
    if not 0 <= first_line <= last_line < len(segments):
        raise TrimRefused("Those lines aren't in the transcript any more.")

    total = _length(meta, segments)
    start, end = 0.0, total
    # A speaker track's clock drifts from the mic's (ADR 0005). Transcript times
    # are the mic's, so the same words can sit this much later or earlier in the
    # audio, and the cut has to reach that much further.
    lags = [lag for _, lag in meta.drift_offsets or []]
    if first_line > 0:
        said_before = max(s.end for s in segments[:first_line])
        start = max(said_before, segments[first_line].start - _PAD_SECONDS)
        start += max([0.0, *(-lag for lag in lags)])
    if last_line < len(segments) - 1:
        said_after = min(s.start for s in segments[last_line + 1 :])
        end = min(said_after, segments[last_line].end + _PAD_SECONDS)
        end -= max([0.0, *lags])
    end = min(end, total)

    kept = _kept(segments, first_line, last_line, start, end)
    if start <= 0 and end >= total:
        raise TrimRefused("That keeps the whole meeting, so there is nothing to cut.")
    if not kept:
        raise TrimRefused(
            "People talk over each other there, so those lines can't be kept "
            "apart from the rest. Choose a wider part."
        )
    return TrimPlan(
        first_line=first_line,
        last_line=last_line,
        start=start,
        end=end,
        total=total,
        removed_lines=[i for i in range(len(segments)) if i not in kept],
        removed_marks=sum(not start <= mark < end for mark in meta.marks),
        has_summary=get_summary(recording_id) is not None,
        todos=meeting_todo_count(recording_id),
        version=_version(transcript),
    )


def trim(
    recording_id: str, first_line: int, last_line: int, version: str
) -> RecordingMeta:
    """Cuts for good. `version` is from the plan the user agreed to."""
    # A voice named a moment ago is still being learned from this audio.
    voice_memory.wait()
    with audio_files.lock:
        agreed = plan(recording_id, first_line, last_line)
        if agreed.version != version:
            raise TrimRefused("The transcript changed. Check the lines again.")
        meta, transcript = _check(recording_id)
        start, end = agreed.start, agreed.end
        audio = [Path(p) for f in _AUDIO_FIELDS if (p := getattr(meta, f))]
        try:
            for path in audio:
                _write_part(path, start, end)
            duration = end - start
            if meta.audio_path:
                duration = _seconds(Path(f"{meta.audio_path}{_TMP}"))
            journal = _Journal(
                transcript=transcript.model_copy(
                    update={
                        "segments": [
                            _moved(segment, start, end)
                            for i, segment in enumerate(transcript.segments)
                            if i not in agreed.removed_lines
                        ]
                    }
                ),
                duration_seconds=duration,
                marks=[m - start for m in meta.marks if start <= m < end],
                drift_offsets=_moved_offsets(meta.drift_offsets, start, end),
                trimmed_at=datetime.now(UTC).isoformat(),
                audio=[path.name for path in audio],
            )
            storage.replace_text(_journal_path(recording_id), journal.model_dump_json())
        except BaseException:
            # Nothing has changed yet.
            for path in audio:
                Path(f"{path}{_TMP}").unlink(missing_ok=True)
            raise
        return _apply(recording_id, journal)


def is_unfinished(recording_id: str) -> bool:
    """Whether a cut of this meeting stopped partway, so it may still hold some
    of what was meant to go."""
    return _journal_path(recording_id).exists()


def finish_interrupted() -> None:
    """Finishes cuts that a crash or quit left half done. Call at startup."""
    for path in storage.RECORDINGS_DIR.glob("*.trim.json"):
        recording_id = path.name.removesuffix(".trim.json")
        try:
            journal = _Journal.model_validate_json(path.read_bytes())
            with audio_files.lock:
                _apply(recording_id, journal)
        except Exception:  # noqa: BLE001 - tried again at the next launch
            _log.exception("Couldn't finish cutting meeting %s", recording_id)
    # Without a journal, a cut never got as far as changing anything.
    for path in storage.RECORDINGS_DIR.glob(f"*{_TMP}"):
        recording_id = path.name.split(".", 1)[0]
        if not _journal_path(recording_id).exists():
            path.unlink(missing_ok=True)


def _apply(recording_id: str, journal: _Journal) -> RecordingMeta:
    meta = storage.load_meta(recording_id)
    if meta is None:
        raise TrimRefused("The meeting was deleted.")
    for name in journal.audio:
        tmp = storage.RECORDINGS_DIR / f"{name}{_TMP}"
        if tmp.exists():
            tmp.replace(storage.RECORDINGS_DIR / name)
    transcription.replace_result(journal.transcript)
    # Made from the whole meeting, so they can repeat what was cut.
    delete_summary(recording_id)
    delete_todos(recording_id)
    delete_from_backups(recording_id)
    voice_memory.relearn(recording_id)

    changes: dict = {
        "duration_seconds": journal.duration_seconds,
        "marks": journal.marks,
        "drift_offsets": journal.drift_offsets,
        "speaker_start_offset_ms": 0.0,
        # A backup from before the cut must not fill the audio back in.
        "audio_left_out": False,
        "trimmed_at": journal.trimmed_at,
    }
    if meta.named_by == "summary":
        changes |= {"name": default_name(meta.created_at), "named_by": "default"}
    updated = storage.update_meta(recording_id, **changes)
    assert updated is not None
    _journal_path(recording_id).unlink(missing_ok=True)
    return updated


def _check(recording_id: str) -> tuple[RecordingMeta, TranscriptResult]:
    meta = storage.load_meta(recording_id)
    if meta is None:
        raise TrimRefused("Meeting not found.")
    # Cutting again now would cut some files twice.
    if is_unfinished(recording_id):
        raise TrimRefused("Quit and reopen Scribe to finish an earlier cut.")
    if meta.status != RecordingStatus.STOPPED:
        raise TrimRefused("Stop the recording first.")
    if transcription.get_job(recording_id).status in (
        TranscriptionStatus.QUEUED,
        TranscriptionStatus.RUNNING,
    ):
        raise TrimRefused("Wait for the transcript to finish first.")
    if is_writing(recording_id):
        raise TrimRefused("Wait for the summary to finish first.")
    transcript = transcription.get_result(recording_id)
    if transcript is None or not transcript.segments:
        raise TrimRefused("Transcribe the meeting first.")
    return meta, transcript


def _journal_path(recording_id: str) -> Path:
    return storage.RECORDINGS_DIR / f"{recording_id}.trim.json"


def _version(transcript: TranscriptResult) -> str:
    return hashlib.sha256(transcript.model_dump_json().encode()).hexdigest()


def _seconds(path: Path) -> float:
    info = sf.info(str(path))
    return info.frames / info.samplerate


def _length(meta: RecordingMeta, segments: list[TranscriptSegment]) -> float:
    if meta.audio_path:
        return _seconds(Path(meta.audio_path))
    return max(meta.duration_seconds or 0.0, *(s.end for s in segments))


def _kept(
    segments: list[TranscriptSegment],
    first_line: int,
    last_line: int,
    start: float,
    end: float,
) -> set[int]:
    """The chosen lines that are mostly inside the part that is kept."""
    return {
        i
        for i in range(first_line, last_line + 1)
        if start <= (segments[i].start + segments[i].end) / 2 < end
    }


def _moved(segment: TranscriptSegment, start: float, end: float) -> TranscriptSegment:
    return segment.model_copy(
        update={
            "start": max(0.0, segment.start - start),
            "end": min(segment.end, end) - start,
        }
    )


def _moved_offsets(
    offsets: list[tuple[float, float]] | None, start: float, end: float
) -> list[tuple[float, float]] | None:
    if not offsets:
        return None
    # The last one before the cut still applies to the start of what is kept.
    before = [lag for at, lag in offsets if at <= start]
    moved = [(at - start, lag) for at, lag in offsets if start < at < end]
    if before:
        moved.insert(0, (0.0, before[-1]))
    return moved or None


def _write_part(path: Path, start: float, end: float) -> None:
    """Saves the part of `path` to keep beside it, a block at a time, so a long
    meeting doesn't have to fit in memory."""
    with sf.SoundFile(str(path)) as source:
        first = min(math.ceil(start * source.samplerate), source.frames)
        frames = max(0, min(int(end * source.samplerate), source.frames) - first)
        dtype = "int16" if source.subtype == "PCM_16" else "float64"
        with sf.SoundFile(
            f"{path}{_TMP}",
            "w",
            source.samplerate,
            source.channels,
            subtype=source.subtype,
            format=source.format,
        ) as out:
            source.seek(first)
            for block in source.blocks(
                blocksize=_BLOCK_FRAMES, frames=frames, dtype=dtype
            ):
                out.write(block)
            if not frames:
                # A FLAC with no samples can't be read back.
                out.write(np.zeros((1, source.channels), dtype=np.int16))
