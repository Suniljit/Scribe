"""Turns an audio or video file the user chose into a meeting's saved audio
(ADR 0022). PyAV carries its own FFmpeg, so no ffmpeg command is needed."""

from datetime import UTC, datetime
from pathlib import Path

import av
import numpy as np
import soundfile as sf

from app.config import RECORDINGS_DIR, SAMPLE_RATE

# Cameras and editors without a clock write dates like 1904 or 1970.
_EARLIEST_YEAR = 2000


class UnusableFile(Exception):
    """The message says why, for the user."""


def upload_path(recording_id: str) -> Path:
    return RECORDINGS_DIR / f"{recording_id}.import.tmp"


def delete_leftovers() -> None:
    """Removes what a quit or crash during an import left behind."""
    for path in RECORDINGS_DIR.glob("*.import*.tmp"):
        path.unlink(missing_ok=True)


def extract_audio(source: Path, target: Path) -> tuple[float, datetime | None]:
    """Saves the sound of `source` at `target` as Scribe saves recordings: mono
    FLAC at SAMPLE_RATE. Returns its length in seconds, and when the file says it
    was recorded. `target` only appears once it is complete."""
    partial = target.with_name(f"{target.stem}.import.flac.tmp")
    try:
        # Nothing but local files, as some formats can point elsewhere.
        with av.open(str(source), options={"protocol_whitelist": "file"}) as media:
            if not media.streams.audio:
                raise UnusableFile("This file has no sound.")
            recorded_at = _recorded_at(media.metadata.get("creation_time"))
            frames = _write_audio(media, media.streams.audio[0], partial)
        if frames == 0:
            raise UnusableFile("This file has no sound.")
        partial.replace(target)
        return frames / SAMPLE_RATE, recorded_at
    except av.error.FFmpegError as exc:
        raise UnusableFile("Scribe can't read this file.") from exc
    finally:
        partial.unlink(missing_ok=True)


def _write_audio(media, stream, path: Path) -> int:
    """Piece by piece, so a long video doesn't have to fit in memory."""
    resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
    written = 0
    with sf.SoundFile(
        str(path), "w", SAMPLE_RATE, 1, subtype="PCM_16", format="FLAC"
    ) as out:

        def write(frame) -> None:
            nonlocal written
            for resampled in resampler.resample(frame):
                samples = (
                    resampled.to_ndarray().reshape(-1).astype(np.int16, copy=False)
                )
                out.write(samples)
                written += len(samples)

        for packet in media.demux(stream):
            try:
                decoded = packet.decode()
            except av.error.InvalidDataError:
                continue  # one damaged spot shouldn't lose the whole meeting
            for frame in decoded:
                write(frame)
        if written:
            write(None)  # what the resampler still holds
    return written


def _recorded_at(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        when = datetime.fromisoformat(value)
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def choose_date(*candidates: datetime | None) -> datetime:
    """The first believable date of a recording, else now."""
    now = datetime.now(UTC)
    for when in candidates:
        if when and when.year >= _EARLIEST_YEAR and when <= now:
            return when.astimezone(UTC)
    return now
